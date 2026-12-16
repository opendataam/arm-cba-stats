"""Normalized time series from CBA workbooks that have no complete JSON export.

Exchange rates (section 227), financial-market interest rates (221), GDP by production and expenditure
(28, 297), loans by region (114), loan portfolio and term deposit rates and volumes (116, 117), payment cards
(235, 237), investment companies (72, 73), pension funds (75, 213), money transfers (42, 253, 303),
international reserves (102), the IMF reserve template (223, 36) and the other declared tables are published only
as XLS/XLSX workbooks. Every non-empty cell is already preserved in raw_xlsx_cell;
this module reads those cells for the tables declared in TABLES and turns them into dim_series/observation
records with frequency, measure, unit, edge-zero status and cell-level lineage.

The English workbook is canonical. Armenian labels come from the Armenian workbook: its series are matched to
the English ones by equal values, never by position alone, and both cells are kept in observation_source so
the cross-language QC check compares them.
"""

import calendar
import difflib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import pairwise

from . import series_meta
from .parser import number, period
from .utils import clean_text, contains_armenian, stable_id

log = logging.getLogger(__name__)

EN_MONTHS = {name.casefold(): index for index, name in enumerate(calendar.month_abbr) if name}
EN_MONTHS |= {name.casefold(): index for index, name in enumerate(calendar.month_name) if name}
HY_MONTHS = {
    "հունվար": 1, "փետրվար": 2, "մարտ": 3, "ապրիլ": 4, "մայիս": 5, "հունիս": 6,
    "հուլիս": 7, "օգոստոս": 8, "սեպտեմբեր": 9, "հոկտեմբեր": 10, "նոյեմբեր": 11, "դեկտեմբեր": 12,
}
UNIT_MARKER = re.compile(r"^\(?\s*%\s*\)?$")
ROMAN_QUARTERS = {"I": 1, "II": 2, "III": 3, "IV": 4}


def month_number(word: str) -> int | None:
    """Month of an English or Armenian month name, tolerating a typo in longer names ("Օգոոստոս")."""
    month = EN_MONTHS.get(word) or HY_MONTHS.get(word)
    if month or len(word) < 5:
        return month
    names = [*EN_MONTHS, *HY_MONTHS]
    close = difflib.get_close_matches(word, names, n=1, cutoff=0.85)
    return (EN_MONTHS.get(close[0]) or HY_MONTHS.get(close[0])) if close else None
FOOTNOTE = re.compile(r"(?<=[^\d\s(=])\s*\d$")


@dataclass(frozen=True)
class Layout:
    """Cell coordinates (1-based) of one language version of a table."""
    first: int                       # first data row (rows layout) or first label row (columns layout)
    header_rows: tuple = ()          # rows layout: header rows forming the column label, top to bottom
    period_col: int = 1              # rows layout: column with periods
    period_row: int = 0              # columns layout: row with periods
    year_row: int = 0                # columns layout: optional row with years for month names
    label_col: int = 1               # columns layout: column with row labels
    code_col: int = 0                # columns layout: optional column with classification codes
    first_col: int = 2               # first value column
    last: int = 0                    # last row of the table when a sheet stacks several tables (0: sheet end)
    label_cols: tuple = ()           # columns/grouped layouts: several label columns, joined outer to inner;
                                     # an empty outer cell (merged cell) inherits the label above
    title_cell: tuple | None = None  # (row, col) of a block title appended to the sheet title
    title_rows: tuple = (1, 2)       # rows holding the sheet title; () when every block has its own title
    period_cell: tuple | None = None  # snapshot layout: (row, col) of the cell giving the date of the table
    header_cells: tuple = ()         # (row, col, text) of header cells this language version leaves empty,
                                     # with the text of the matching cell of the other version
    row_label_cells: tuple = ()      # (row, col, text) of row label cells the sheet leaves empty
    horizon_col: int = 0             # long layout: column with the forecast horizon of each row
    last_period_cell: tuple | None = None  # rows layout: (row, col) of the date of the last row, when the rows
                                     # name months without years; earlier rows count back month by month


@dataclass(frozen=True)
class Table:
    key: str                         # stable identity, part of every series_id hash
    section: int
    en_file: str                     # exact original file names of the English and Armenian workbooks
    hy_file: str
    sheet: int
    layout: str                      # "rows": periods down a column; "columns": periods across a row;
                                     # "blocks": one stacked block per period (monthly volume-and-rate tables);
                                     # "grouped": a group of component columns per period (GDP income approach);
                                     # "sheets": one sheet per period, items by columns (card transactions);
                                     # "snapshot": items by columns for the one period of period_cell;
                                     # "template": the IMF reserve template, one sheet per month (reserve_template);
                                     # "long": one row per period, item and forecast horizon, statistics by column
    frequency: str
    measure: str
    unit: str | None                 # None: per-column currency units (exchange rates)
    en: Layout
    hy: Layout
    unit_text: str | None = None     # regex that the English title rows must contain, guarding the unit
    levels: tuple = ()               # columns layout: regexes of group levels in English labels
    leaf_pattern: str | None = None  # columns layout: leaves that inherit the group path
    strip_footnotes: bool = False
    amount_row: int = 0              # exchange rates: row with the number of foreign-currency units
    unit_cell: tuple | None = None   # (row, col) whose text unit_text must match, instead of the title rows
    ignore_headers: str | None = None  # header texts that are not part of a series label, e.g. "Annual"
    skip_rows: str | None = None     # columns layout: label rows that are neither groups nor series (unit notes)
    unit_basis: str = "label"        # how the unit was established when the declaration overrides the sheet
    unit_note: str | None = None     # evidence for a unit that differs from the sheet's own label
    components: tuple = ()           # grouped layout: one Component per column of a period group
    group_rows: int = 0              # the outer label column names groups of this many value rows, in the order
                                     # of the leading codes of the names (see row_labels)
    code_parents: bool = False       # prefix row labels with the label of the parent code ("2.1" under "2")
    label_units: tuple = ()          # (regex of the normalized top-level label, unit[, scale]) per series, the
                                     # first match wins: units that differ by row or column group
    child_rows: str | None = None    # regex of normalized row labels ("male") prefixed with the label of the
                                     # nearest row above that does not match it
    more_sheets: tuple = ()          # rows layout: sheets that continue the series of table.sheet over earlier
                                     # periods; series are joined by label
    more_files: tuple = ()           # template layout: further (English, Armenian) workbooks read like the first
    source_lang: str = "en"          # "hy": CBA publishes only the Armenian workbook, named by en_file; labels are
                                     # Armenian and their English and Russian come from reviewed translations
    group_width: int = 0             # grouped layout: columns per period; only the first column's period is read
                                     # (the factoring workbook repeats a wrong date in the second column)
    parent_rows: str | None = None   # regex of normalized row labels ("1. ...") that prefix the rows below them
    header_units: tuple = ()         # (regex of the normalized innermost column header, unit[, scale]) pairs
    sheet_names: str | None = None   # sheets layout: regex selecting the sheets of the table among other tables
    merged_cells: tuple = ()         # grouped layout: (row, component offset) of values merged over several
                                     # columns (a total written in the first column of a split); not stored
    period_fixes: tuple = ()         # (published period text, corrected text) of typed periods that cannot be read
    title_text: tuple = ()           # (English, Armenian) title of a table whose sheet has no title
    code_legend: tuple = ()          # rows layout: (first row, last row, code col, name col) of a legend that
                                     # names the column codes ("N1(2)": "Regulatory capital to risk-weighted assets")
    block: int = 0                   # dim_series.table_index of a table that shares its sheet with others, instead
                                     # of the sheet number; unique within the workbook (sheet * 10 + order when
                                     # the workbook has other sheets)
    hy_history: bool = False         # the Armenian table starts earlier: its periods before the first English
                                     # period are stored from the Armenian workbook (paired series only)


@dataclass(frozen=True)
class Component:
    """One column of every period group in a grouped table, declared instead of read from the header."""
    header: str                      # regex the normalized English header must match, guarding the declaration
    label_en: str
    label_hy: str
    measure: str
    unit: str
    scale: float = 1.0               # observation.scale_factor: value * scale is expressed in the unit


def _rows(key, en_file, hy_file, header, first, hy_header=None, hy_first=None, **kwargs):
    return Table(key=key, section=221, en_file=en_file, hy_file=hy_file, sheet=1, layout="rows",
                 frequency="monthly", measure="value", unit="percent", strip_footnotes=True,
                 en=Layout(first=first, header_rows=header),
                 hy=Layout(first=hy_first or first, header_rows=hy_header or header), **kwargs)


def _gdp(prefix, section, en_file, hy_file, quarterly, chain_linked=((4, 2015),)):
    """GDP workbook: current prices, structure, real growth and (quarterly) chain-linked indices per sheet."""
    frequency = "quarterly" if quarterly else "annual"
    layout = Layout(first=4, period_row=3, label_col=2, code_col=1, first_col=3)
    sheets = [
        (1, "current_prices", "value", "million_amd", r"at current prices, million armenian dram"),
        (2, "structure", "share_of_total", "percent", r"percent as of total"),
        (3, "volume_index", "same_period_previous_year", "percent_index",
         r"real growth rates, to corresponding quarter" if quarterly else r"real growth rates, to previous year"),
    ]
    if quarterly:
        for sheet, base in chain_linked:
            name = "chain_linked_index" if base == 2015 else f"chain_linked_index_{base}"
            sheets.append((sheet, name, "base_index", f"index_{base}_100", rf"{base}=100"))
    return [Table(key=f"{prefix}/{frequency}/{name}", section=section, en_file=en_file, hy_file=hy_file, sheet=sheet,
                  layout="columns", frequency=frequency, measure=measure, unit=unit, en=layout, hy=layout,
                  unit_text=unit_text)
            for sheet, name, measure, unit, unit_text in sheets]


def _loans_by_sector():
    """Loans to residents by sector of the economy (section 233)."""
    en_file, hy_file = "7_loans by branches_eng.xlsx", "7_loans by branches_arm.xlsx"
    nace = Layout(first=6, period_row=4, header_rows=(5,), label_col=1, first_col=2)
    return [
        Table(key="loans_by_sector/banks", section=233, en_file=en_file, hy_file=hy_file, sheet=1, layout="columns",
              frequency="monthly", measure="value", unit="million_amd", strip_footnotes=True,
              en=Layout(first=1, period_row=4), hy=Layout(first=5, period_row=9, year_row=8),
              unit_cell=(2, 1), unit_text=r"mln amd", levels=(r"loans\s+to residents by fields",),
              leaf_pattern=r".", skip_rows=r"^(\(end of period|\(ժամանակահատվածի|ոլորտ$)"),
        Table(key="loans_by_sector_nace/banks", section=233, en_file=en_file, hy_file=hy_file, sheet=2,
              layout="grouped", frequency="monthly", measure="value", unit="thousand_amd", strip_footnotes=True,
              en=nace, hy=nace, unit_cell=(2, 1), unit_text=r"thousand amd"),
        Table(key="loans_by_sector_nace/credit_organizations", section=233, en_file=en_file, hy_file=hy_file, sheet=3,
              layout="grouped", frequency="monthly", measure="value", unit="thousand_amd", strip_footnotes=True,
              en=nace, hy=nace, unit_cell=(2, 1), unit_text=r"thousand amd"),
    ]


def _transfers():
    """Money transfers of individuals through Armenian banks by country (sections 194, 247 and 251)."""
    monthly = Layout(first=6, period_row=4, year_row=3, header_rows=(4, 5), label_col=1, first_col=2)
    annual = Layout(first=6, period_row=3, header_rows=(4, 5), label_col=1, first_col=2)
    banks_en, banks_hy = "5_Money_transfers_of_individuals_by_countries-eng.xlsx", "5_Money_transfers_of_individuals_by_countries-arm.xlsx"
    count_en = "5_Money_transfers_of_individuals_by_countries-quantities_eng.xlsx"
    count_hy = "5_Money_transfers_of_individuals_by_countries-quantities_arm.xlsx"
    systems_en, systems_hy = "Through money transfer systems_by_countries_eng.xlsx", "Through money transfer systems_by_countries_arm.xlsx"
    annual_header = r"^(annual|տարեկան)$"
    common = {"layout": "grouped", "measure": "value"}
    return [
        Table(key="money_transfers_by_country/monthly/thousand_usd", section=194, en_file=banks_en, hy_file=banks_hy,
              sheet=1, frequency="monthly", unit="thousand_usd", en=monthly, hy=monthly, unit_cell=(3, 1),
              unit_text=r"\(thousand usd\)", **common),
        Table(key="money_transfers_by_country/annual/thousand_usd", section=194, en_file=banks_en, hy_file=banks_hy,
              sheet=2, frequency="annual", unit="thousand_usd", en=annual, hy=annual, unit_cell=(3, 1),
              unit_text=r"\(thousand usd\)", ignore_headers=annual_header, **common),
        Table(key="money_transfers_by_country/monthly/million_amd", section=194, en_file=banks_en, hy_file=banks_hy,
              sheet=3, frequency="monthly", unit="million_amd", en=monthly, hy=monthly, unit_cell=(3, 1),
              unit_text=r"\(mln amd\)", **common),
        Table(key="money_transfers_by_country/annual/million_amd", section=194, en_file=banks_en, hy_file=banks_hy,
              sheet=4, frequency="annual", unit="million_amd", en=annual, hy=annual, unit_cell=(3, 1),
              unit_text=r"\(thousand usd\)", ignore_headers=annual_header, unit_basis="cross_check",
              unit_note="Sheet 'annual in AMD' is labelled (thousand USD), but every annual value equals the sum of the "
                        "monthly values of sheet 'monthly in AMD' in million AMD (e.g. Australia inflow 2013: 1337.51).",
              **common),
        Table(key="money_transfers_by_country_quantity/monthly", section=247, en_file=count_en, hy_file=count_hy,
              sheet=1, frequency="monthly", unit="piece", en=monthly, hy=monthly, unit_cell=(4, 1),
              unit_text=r"^quantity$", **common),
        Table(key="money_transfers_by_country_quantity/annual", section=247, en_file=count_en, hy_file=count_hy,
              sheet=2, frequency="annual", unit="piece", en=annual, hy=annual, unit_cell=(4, 1),
              unit_text=r"^quantity$", ignore_headers=annual_header, **common),
        Table(key="money_transfer_systems_by_country/monthly", section=251, en_file=systems_en, hy_file=systems_hy,
              sheet=1, frequency="monthly", unit="thousand_usd",
              en=Layout(first=6, period_row=4, year_row=3, header_rows=(5,), label_col=1, first_col=2),
              hy=Layout(first=6, period_row=4, year_row=3, header_rows=(5,), label_col=1, first_col=2),
              unit_cell=(4, 1), unit_text=r"\(thousand usd\)", **common),
        Table(key="money_transfer_systems_by_country/annual", section=251, en_file=systems_en, hy_file=systems_hy,
              sheet=2, frequency="annual", unit="thousand_usd",
              en=Layout(first=6, period_row=4, header_rows=(5,), label_col=1, first_col=2),
              hy=Layout(first=6, period_row=4, header_rows=(5,), label_col=1, first_col=2),
              unit_cell=(4, 1), unit_text=r"\(thousand usd\)", **common),
    ]


def _rates_and_volumes(section, key, en_file, hy_file):
    """Bank loan portfolio (116) and term deposits (117): AMD and FX blocks of rate and volume column pairs."""
    components = (
        Component(r"^%$", "Interest rate", "Տոկոսադրույք", "value", "percent", 100.0),
        Component(r"^amd thousand$", "Volume", "Ծավալ", "value", "thousand_amd"),
    )
    note = ("Volumes in thousand AMD (AMD equivalent for FX) as stated in the column headers; interest rates are "
            "Excel fractions formatted as percentages (0.0955 is shown as 9.55%), so observation.scale_factor = 100 "
            "expresses them in percent")
    return [Table(key=f"{key}/{currency}", section=section, en_file=en_file, hy_file=hy_file, sheet=1,
                  layout="grouped", frequency="monthly", measure="value", unit=None, components=components,
                  unit_note=note, en=layout, hy=layout, block=block)
            for block, currency, layout in (
                (1, "amd", Layout(first=7, last=12, period_row=5, header_rows=(6,), label_cols=(2, 3), first_col=4,
                                  title_cell=(4, 2))),
                (2, "fx", Layout(first=18, last=23, period_row=16, header_rows=(17,), label_cols=(2, 3), first_col=4,
                                 title_cell=(15, 2))),
            )]


def _loans_by_region():
    """Loans, leasing, factoring, letters of credit and repo by region of use (114): by maturity and by currency."""
    en_file, hy_file = "Loans_by_regions_timeseries_eng.xlsx", "Loans_by_regions_timeseries_arm.xlsx"
    return [Table(key=f"loans_by_region/{breakdown}", section=114, en_file=en_file, hy_file=hy_file, sheet=1,
                  layout="columns", frequency="monthly", measure="value", unit="thousand_amd", group_rows=2,
                  unit_cell=(3, 2), unit_text=r"^amd thousand$", block=block,
                  en=Layout(first=first, last=last, period_row=first - 1, label_cols=(2, 3), first_col=4),
                  hy=Layout(first=first, last=last, period_row=first - 1, label_cols=(2, 3), first_col=4))
            for block, breakdown, first, last in ((1, "maturity", 5, 26), (2, "currency", 30, 51))]


def _payment_cards():
    """Payment cards in circulation (237) and card transactions (235), quarterly."""
    cards = Layout(first=7, last=31, period_row=4, header_rows=(5, 6), label_col=2, code_col=1, first_col=3)
    tables = [
        # Rows 32-36 repeat the brand totals under "Total"; the total of all cards is their sum.
        Table(key="payment_cards", section=237, en_file="Number_of_payment_cards_eng.xls",
              hy_file="Number_of_payment_cards_arm.xls", sheet=1, layout="grouped", frequency="quarterly",
              measure="value", unit="piece", code_parents=True, en=cards, hy=cards),
    ]
    for order, (block, title_row, first) in enumerate((("ra_cards_in_ra", 2, 6), ("ra_cards_abroad", 18, 22),
                                                        ("foreign_cards_in_ra", 34, 38)), 1):
        layouts = {lang: Layout(first=first, last=first + 9, header_rows=(first - 2, first - 1), label_col=2,
                                code_col=1, first_col=3, title_rows=(), title_cell=(title_row, col))
                   for lang, col in (("en", 1), ("hy", 2))}
        tables.append(Table(
            key=f"card_transactions/{block}", section=235, en_file="Payment_card_transactions_eng.xls",
            hy_file="Payment_card_transactions_arm.xls", sheet=1, layout="sheets", frequency="quarterly",
            measure="value", unit=None, strip_footnotes=True, code_parents=True, unit_cell=(3, 5),
            unit_text=r"^\(mm amd\)$", label_units=((r"^volume$", "million_amd"), (r"^number$", "piece")),
            en=layouts["en"], hy=layouts["hy"], block=order))
    return tables


def _investment_companies():
    """Balance sheet (72: year ends 2003-2008 over monthly values from 2009) and turnover (73) of investment
    companies."""
    main_en, main_hy = "IC_main ind_eng.xls", "IC_main ind_arm.xls"
    common = {"layout": "rows", "measure": "value", "unit": "million_amd", "strip_footnotes": True,
              "unit_cell": (3, 1), "unit_text": r"^mln amd$"}
    annual, monthly = Layout(first=5, last=10, header_rows=(4,)), Layout(first=11, header_rows=(4,))
    return [
        Table(key="investment_companies/annual", section=72, en_file=main_en, hy_file=main_hy, sheet=1,
              frequency="annual", en=annual, hy=annual, block=1, **common),
        Table(key="investment_companies/monthly", section=72, en_file=main_en, hy_file=main_hy, sheet=1,
              frequency="monthly", en=monthly, hy=monthly, block=2, **common),
        Table(key="investment_companies_turnover", section=73, en_file="IC_turnover_eng.xls",
              hy_file="IC_turnover_arm.xls", sheet=1, frequency="monthly", en=Layout(first=5, header_rows=(4,)),
              hy=Layout(first=5, header_rows=(4,)), **common),
    ]


def _pension_funds():
    """Mandatory pension funds: monthly time series (213) and the tables of the last month (75)."""
    series_en, series_hy = "PF_series_eng.xlsx", "PF_series_arm.xlsx"
    funds_en, funds_hy = "PF_eng.xlsx", "PF_arm.xlsx"
    members = Layout(first=3, header_rows=(1, 2), title_rows=())
    tables = [
        Table(key="pension_system/assets", section=213, en_file=series_en, hy_file=series_hy, sheet=1,
              more_sheets=(2,), layout="rows", frequency="monthly", measure="value", unit="amd",
              unit_text=r"\(amd\)", en=Layout(first=4, header_rows=(3,)), hy=Layout(first=4, header_rows=(3,))),
        Table(key="pension_system/members_and_shares", section=213, en_file=series_en, hy_file=series_hy, sheet=3,
              layout="rows", frequency="monthly", measure="value", unit=None, en=members, hy=members,
              label_units=((r"^number of shares$", "piece"), (r"^number of members$", "person"))),
    ]

    def snapshot(first, last, header_rows, period_cell, **kwargs):
        return Layout(first=first, last=last, header_rows=header_rows, label_col=1, first_col=2,
                      period_cell=period_cell, **kwargs)

    assets = snapshot(10, 23, (7, 8, 9), (4, 3), title_rows=(3,))
    # The Armenian sheet has no "Total" over the last two columns (the English one has).
    hy_assets = snapshot(10, 23, (7, 8, 9), (4, 3), title_rows=(3,), header_cells=((7, 8, "Ընդամենը"),))
    shares = snapshot(5, 22, (4,), (1, 1), title_rows=(), title_cell=(1, 1))
    people = snapshot(28, 45, (27,), (25, 1), title_rows=(), title_cell=(25, 1))
    changes = snapshot(4, 23, (3,), (1, 1), title_rows=(), title_cell=(1, 1))
    issuance = Layout(first=31, header_rows=(29, 30), last_period_cell=(1, 1), title_rows=(), title_cell=(27, 1))
    common = {"section": 75, "en_file": funds_en, "hy_file": funds_hy, "frequency": "monthly", "measure": "value"}
    return tables + [
        Table(key="pension_funds/assets", sheet=1, layout="snapshot", unit=None, en=assets, hy=hy_assets,
              strip_footnotes=True, unit_cell=(5, 1), unit_text=r"^tnd amd$",
              label_units=((r"^net asset value per share", "amd"), (r"yield", "percent", 100.0),
                           (r".", "thousand_amd")),
              unit_note="Thousand AMD as stated above the table, except the net asset value per share (AMD) and "
                        "the yields, which are Excel fractions (0.0826 is 8.26%) with observation.scale_factor = "
                        "100", **common),
        Table(key="pension_funds/shares_by_age", sheet=2, layout="snapshot", unit="piece", en=shares, hy=shares,
              unit_cell=(3, 1), unit_text=r"^num$", child_rows=r"^(male|female|արական սեռի|իգական սեռի)$",
              block=21, **common),
        Table(key="pension_funds/members_by_age", sheet=2, layout="snapshot", unit="person", en=people, hy=people,
              unit_cell=(26, 1), unit_text=r"^people$", child_rows=r"^(male|female|արական սեռի|իգական սեռի)$",
              block=22, **common),
        Table(key="pension_funds/share_changes", sheet=3, layout="snapshot", unit="piece", en=changes, hy=changes,
              unit_cell=(2, 1), unit_text=r"^num$", block=31, **common),
        Table(key="pension_funds/share_issuance_redemption", sheet=3, layout="rows", unit="thousand_amd",
              en=issuance, hy=issuance, block=32, unit_basis="cross_check", hy_history=True,
              unit_note="Table 5 names months without years: they are counted back from the month of Table 4 on "
                        "the same sheet (October 2026 in the 2026 edition) and checked against the years that the "
                        "Armenian table writes next to December and January. The English table states no unit; the "
                        "Armenian one states thousand AMD. Both are confirmed by section 213: the monthly net "
                        "change equals the change in the number of shares times the net asset value per share "
                        "with a median difference of 1.9% in 2019-2026 and 3.1% in 2015-2018 (over 40% when "
                        "shifted by a year). The English table starts in January 2019; August 2014 - December 2018 "
                        "are read from the Armenian table.", **common),
    ]


def _transfer_totals():
    """Money transfers of individuals through Armenian banks: totals (303), by currency (42) and by region (253)."""
    flows = r"^(inflow|outflow|net inflow)$"
    total_en = "5_Money_transfers_of_individuals_total-eng_0.xls"
    total_hy = "5_Money_transfers_of_individuals_total-arm_0.xls"
    currency_en = "5_Money_transfers_of_individuals_total_by currencies_eng.xls"
    currency_hy = "5_Money_transfers_of_individuals_total_by currencies_arm.xls"
    region_en = "Statistics of individual transfers by region_eng.xlsx"
    region_hy = "Statistics of individual transfers by region_arm.xlsx"
    totals = Layout(first=5, period_row=4, label_col=1, first_col=2)
    currencies = Layout(first=5, period_row=3, label_col=1, first_col=2)
    by_month = Layout(first=6, period_row=4, year_row=3, header_rows=(4, 5), label_col=1, first_col=2)
    by_year = Layout(first=6, period_row=4, header_rows=(4, 5), label_col=1, first_col=2)
    tables = [Table(key=f"money_transfers_total/{frequency}/{unit}", section=303, en_file=total_en,
                    hy_file=total_hy, sheet=sheet, layout="columns", frequency=frequency, measure="value", unit=unit,
                    en=totals, hy=totals, unit_cell=(3, 1), unit_text=unit_text, levels=(flows,),
                    leaf_pattern=r"^of which non-commercial$")
              for sheet, frequency, unit, unit_text in (
                  (1, "monthly", "thousand_usd", r"^\(thousand usd\)$"), (2, "annual", "thousand_usd", r"^\(thousand usd\)$"),
                  (3, "monthly", "million_amd", r"^\(mln amd\)$"), (4, "annual", "million_amd", r"^\(mln amd\)$"))]
    tables += [Table(key=f"money_transfers_by_currency/{frequency}", section=42, en_file=currency_en,
                     hy_file=currency_hy, sheet=sheet, layout="columns", frequency=frequency, measure="value",
                     unit="thousand_usd", en=currencies, hy=currencies, unit_cell=(2, 1),
                     unit_text=r"^\(thousand usd\)$", levels=(flows, r"^of which non-commercial$"),
                     leaf_pattern=r"^(armenian dram|us dollar|russian ruble|euro|other)$")
               for sheet, frequency in ((1, "monthly"), (2, "annual"))]
    tables += [Table(key=f"money_transfers_by_region/{frequency}/{unit}", section=253, en_file=region_en,
                     hy_file=region_hy, sheet=sheet, layout="grouped", frequency=frequency, measure="value",
                     unit=unit, en=layout, hy=layout, unit_cell=(4, 1), unit_text=unit_text, strip_footnotes=True)
               for sheet, frequency, layout, unit, unit_text in (
                   (1, "monthly", by_month, "thousand_usd", r"^thousand usd$"),
                   (2, "annual", by_year, "thousand_usd", r"^thousand usd$"),
                   (3, "monthly", by_month, "piece", r"^quantity$"),
                   (4, "annual", by_year, "piece", r"^quantity$"))]
    return tables


def _reserves():
    """International reserves (102) and the IMF reserve template (223, with the current-year copy of 36)."""
    common = {"section": 102, "en_file": "International_Reserves_eng_0.xls", "hy_file": "International_Reserves_arm_0.xls",
              "sheet": 1, "layout": "columns", "frequency": "monthly", "measure": "value", "strip_footnotes": True,
              "levels": (r"^gross international reserves$",), "leaf_pattern": r"."}
    tables = [Table(key=f"international_reserves/{unit}", unit=unit, unit_cell=(first, 2), unit_text=unit_text,
                    block=block, en=Layout(first=first, last=first + 5, period_row=4, label_col=1, first_col=3),
                    hy=Layout(first=first + 1, last=first + 6, period_row=5, year_row=4, label_col=1, first_col=3),
                    **common)
              for block, unit, first, unit_text in ((1, "million_usd", 5, r"^usd millions$"),
                                                    (2, "billion_amd", 12, r"^amd billions$"))]
    # Yearly workbooks, latest first, so that a month repeated in an older workbook is its second source.
    years = [f"Reserve_{year}" for year in (2025, 2024, 2023)] + [f"Reserve {year}" for year in range(2022, 2002, -1)]
    tables.append(Table(
        key="reserve_template", section=223, en_file="Reserve_2026_eng.xls", hy_file="Reserve_2026_arm.xls", sheet=1,
        layout="template", frequency="monthly", measure="value", unit="million_usd",
        unit_text=r"in millions of us dollars|us dollars millions",  # the 12.2009 sheet is the IMF reporting form
        more_files=(*((f"{name}_eng.xls", f"{name}_arm.xls") for name in years),
                    ("Reserve_template_eng.xls", "Reserve_template_arm.xls")),
        en=Layout(first=1, label_col=2), hy=Layout(first=1, label_col=1, title_rows=(4, 5)),
        unit_note="Million US dollars as every sheet states; the volume of gold in million fine troy ounces. Section "
                  "223 has one workbook per year from September 2003 and section 36 a copy of the current year, kept "
                  "as a second source of its cells. The English 2013 workbook holds only January 2014, so the months "
                  "of 2013 come from the Armenian archive."))
    return tables


def _credit():
    """SME loans (110), borrowers (215), factoring (111), leasing (294, 296) and the bank lending survey (105).

    Sections 105, 111, 294 and 296 publish only Armenian workbooks.
    """
    tables = []
    for block, name, first, last, heading in ((1, "by_size", 4, 8, 3), (2, "currency_and_rates", 11, 14, 10),
                                              (3, "by_sector", 17, 29, 16), (4, "by_maturity", 32, 35, 31)):
        layout = Layout(first=first, last=last, period_row=3, label_col=2, first_col=3, title_cell=(heading, 2))
        rates = block == 2
        tables.append(Table(
            key=f"sme_loans/{name}", section=110, en_file="SME_eng.xlsx", hy_file="SME_arm.xlsx", sheet=1,
            layout="columns", frequency="monthly", measure="value", unit=None if rates else "thousand_amd",
            unit_cell=(first if rates else heading, 2), unit_text=r"thousand amd", block=block, en=layout, hy=layout,
            label_units=((r"^interest rate", "percent", 100.0), (r"^volume", "thousand_amd")) if rates else (),
            unit_note=("Volumes in thousand AMD; interest rates are Excel fractions (0.1069 is 10.69%) with "
                       "observation.scale_factor = 100") if rates else None))
    borrowers = Layout(first=6, header_rows=(4, 5))
    tables.append(Table(key="borrowers/natural_persons", section=215, en_file="Number_of_borrowers_eng.xlsx",
                        hy_file="Number_of_borrowers_arm.xlsx", sheet=1, layout="rows", frequency="monthly",
                        measure="value", unit="person", strip_footnotes=True, en=borrowers, hy=borrowers))
    factoring = Layout(first=5, last=11, period_row=3, header_rows=(4,), label_cols=(1, 2), first_col=3)
    tables.append(Table(key="factoring", section=111, en_file="Factoring_arm.xlsx", hy_file=None, source_lang="hy",
                        sheet=1, layout="grouped", frequency="monthly", measure="value", unit="thousand_amd",
                        unit_cell=(2, 1), unit_text=r"^հազ[.․]? հհ դրամ$", group_width=2, strip_footnotes=True,
                        en=factoring, hy=factoring))
    leasing_parts = ((1, "portfolio", 6, 8, 15), (2, "by_client", 17, 19, 24), (3, "by_currency", 26, 28, 31),
                     (4, "by_sector", 33, 35, 53), (5, "by_region", 55, 57, 67), (6, "overdue", 69, 69, 69))
    for section, lessor, file in ((294, "banks", "Leasing activities_banks_arm.xlsx"),
                                  (296, "credit_organizations", "Leasing activities_credorgs_arm.xlsx")):
        for block, name, heading, first, last in leasing_parts:
            layout = Layout(first=first, last=last, period_row=4, label_col=2, code_col=1, first_col=3,
                            title_cell=(heading, 1) if heading != first else None)
            tables.append(Table(
                key=f"leasing/{lessor}/{name}", section=section, en_file=file, hy_file=None, source_lang="hy",
                sheet=1, layout="columns", frequency="quarterly", measure="value",
                unit=None if block == 1 else "million_amd", strip_footnotes=True, code_parents=True, block=block,
                unit_cell=None if block == 1 else (heading, 1 if heading != first else 2),
                unit_text=None if block == 1 else r"մլն[.․]? դրամ",
                label_units=((r"մլն[.․]? դրամ", "million_amd"), (r".", "piece")) if block == 1 else (),
                en=layout, hy=layout))
    survey = Layout(first=3, header_rows=(2,), label_col=1, first_col=2, period_cell=(1, 2), title_rows=(),
                    title_cell=(2, 1), header_cells=((2, 7, "Զուտ փոփ․ Տ/Տ"),))
    for sheet, name, prefix in ((1, "business", "Բիզնես"), (2, "mortgage", "Հիպոտեկային"),
                                (3, "consumer", "Սպառողական")):
        tables.append(Table(
            key=f"bank_lending_survey/{name}", section=105, en_file="Bank_Lending_Survey_indicators_arm.xlsx",
            hy_file=None, source_lang="hy", sheet=sheet, layout="sheets", frequency="quarterly", measure="value",
            unit=None, sheet_names=rf"^{prefix}", parent_rows=r"^\d+\.\s", en=survey, hy=survey,
            header_units=((r"զուտ փոփ", "percentage_point"), (r".", "percent")),
            unit_note="Shares of responding banks in percent; the net change from the previous quarter (Ե/Ե) and "
                      "from the same quarter of the previous year (Տ/Տ) in percentage points"))
    return tables


def _financial_system():
    """Financial soundness (134), payment infrastructure (137), the financial system survey (255), insurance claims
    (279), guaranteed deposits (301), capital adequacy and liquidity ratios (306) and the external debt service
    schedule (44)."""
    tables = [Table(
        key="financial_soundness_indicators", section=134, en_file="FSI_indexes_en.xlsx", hy_file="FSI_indexes_am.xlsx",
        sheet=1, layout="columns", frequency="monthly", measure="value", unit="percent", strip_footnotes=True,
        title_text=("Financial soundness indicators", "Ֆինանսական կայունության ցուցանիշներ"),
        en=Layout(first=3, last=12, period_row=2, label_col=1, first_col=2),
        hy=Layout(first=3, last=12, period_row=2, label_col=1, first_col=2), unit_basis="cross_check",
        unit_note="Ratios in percent, as their values show (regulatory capital to risk-weighted assets 18.1 in January "
                  "2012); the sheet states no unit. The methodology of some indicators changed in June 2023 and in "
                  "April 2026, and the profitability ratios use profit before taxes, as the sheet's notes state")]
    infrastructure = {lang: Layout(first=6, last=11, period_row=2, header_rows=(3, 5), label_col=2, code_col=1,
                                   first_col=3, row_label_cells=((6, 2, total),), title_rows=(), title_cell=(2, 2))
                      for lang, total in (("en", "РА Payment card infrastructure"), ("hy", "Ընդամենը"))}
    terminals = Layout(first=17, last=20, period_row=15, header_rows=(16,), label_col=2, code_col=1, first_col=3,
                       title_rows=(), title_cell=(14, 2))
    common = {"section": 137, "en_file": "Payment_card_infrastructure_eng.xls",
              "hy_file": "Payment_card_infrastructure_arm.xls", "sheet": 1, "layout": "grouped",
              "frequency": "quarterly", "measure": "value", "unit": "piece"}
    tables += [
        # Row 6 splits the ATMs of the total row by Yerevan and the regions; the total row writes their sum in its
        # first ATM column, which is not stored again.
        Table(key="payment_infrastructure/devices", en=infrastructure["en"], hy=infrastructure["hy"], group_width=5,
              code_parents=True, merged_cells=((7, 0),), block=1, **common),
        Table(key="payment_infrastructure/terminals", en=terminals, hy=terminals, group_width=2, block=2, **common),
    ]
    statistics = (
        Component(r"^mean", "Mean", "Միջին", "mean", None), Component(r"^standard deviation", "Standard deviation",
                                                                       "Ստանդարտ շեղում", "standard_deviation", None),
        Component(r"^minimum", "Minimum", "Մինիմում", "minimum", None),
        Component(r"^lower quartile", "Lower quartile (Q1)", "Ստորին քվարտիլ (Q1)", "lower_quartile", None),
        Component(r"^median", "Median", "Մեդիան", "median", None),
        Component(r"^upper quartile", "Upper quartile (Q3)", "Վերին քվարտիլ (Q3)", "upper_quartile", None),
        Component(r"^maximum", "Maximum", "Մաքսիմում", "maximum", None))
    survey = Layout(first=2, header_rows=(1,), period_col=1, label_col=2, horizon_col=3, first_col=4, title_rows=())
    survey_titles = {
        "macroeconomic": ("Survey for financial system participants — macroeconomic indicators",
                          "Ֆինանսական համակարգի մասնակիցների հարցում — մակրոտնտեսական ցուցանիշներ"),
        "sectors_and_prices": (
            "Survey for financial system participants — sectors, real estate prices and unemployment",
            "Ֆինանսական համակարգի մասնակիցների հարցում — ճյուղեր, անշարժ գույքի գներ և գործազրկություն")}
    for sheet, name in ((2, "macroeconomic"), (3, "sectors_and_prices")):
        tables.append(Table(
            key=f"financial_system_survey/{name}", section=255, en_file="Banks survey_eng.xlsx",
            hy_file="Banks survey_arm.xlsx", sheet=sheet, layout="long", frequency="quarterly", measure="value",
            unit=None, components=statistics, en=survey, hy=survey, title_text=survey_titles[name],
            label_units=((r"exchange rate|փոխարժեք", "amd_per_usd"), (r"%", "percent")),
            unit_note="Expectations of the surveyed financial system participants, dated by the survey quarter; the "
                      "horizon counts quarters from that quarter. Percent or AMD per USD as the indicator states; "
                      "standard deviations of percentages in percentage points"))
    tables.append(Table(
        key="insurance_claims", section=279, en_file="Insurance_indicators_by_classes_eng.xlsx",
        hy_file="Insurance_indicators_by_classes_arm.xlsx", sheet=1, layout="columns", frequency="quarterly",
        measure="value", unit="thousand_amd", unit_cell=(5, 1), unit_text=r"ousand drams", strip_footnotes=True,
        en=Layout(first=6, period_row=5, label_col=1, first_col=2, title_rows=(3,)),
        hy=Layout(first=6, period_row=5, label_col=1, first_col=2, title_rows=(3,))))
    tables.append(Table(
        key="guaranteed_deposits", section=301, en_file="2․7. Guaranteed deposits.xls", hy_file=None,
        source_lang="hy", sheet=1, layout="rows", frequency="quarterly", measure="value", unit="thousand_amd",
        unit_cell=(2, 5), unit_text=r"^հազ[.․]? դրամ$", strip_footnotes=True,
        en=Layout(first=5, header_rows=(3, 4), title_rows=(1,)), hy=Layout(first=5, header_rows=(3, 4))))
    ratios = {"label_units": ((r".", "percent", 100.0),), "unit_note": "Excel fractions (0.2062 is 20.62%) with "
                                                                         "observation.scale_factor = 100"}
    later = {lang: Layout(first=203, last=243, header_rows=(202,), header_cells=((202, 5, lcr), (202, 6, nsfr)))
             for lang, lcr, nsfr in (("en", "Liquidity coverage ratio", "Net stable funding ratio"),
                                     ("hy", "Իրացվելիության ծածկույթի նորմատիվ",
                                      "Զուտ կայուն ֆինանսավորման նորմատիվ"))}
    common = {"section": 306, "en_file": "Banks_norm_eng.xls", "hy_file": "Banks_norm_arm.xls", "sheet": 1,
              "layout": "rows", "frequency": "monthly", "measure": "value", "unit": None,
              "code_legend": (246, 249, 1, 2), "period_fixes": (("31/01/20010", "31/01/2010"),), **ratios}
    tables += [
        # The sheet starts again in June 2023 with N1 in place of N1(2); the liquidity coverage and net stable
        # funding ratios from January 2025 are headed in the December 2024 row.
        Table(key="bank_ratios/until_may_2023", en=Layout(first=4, last=201, header_rows=(3,)),
              hy=Layout(first=4, last=201, header_rows=(3,)), block=1, **common),
        Table(key="bank_ratios/from_june_2023", en=later["en"], hy=later["hy"], block=2, **common),
    ]
    schedule = Layout(first=10, last=16, header_rows=(6, 7, 8), label_col=1, first_col=2, period_cell=(6, 1),
                      title_rows=(4,))
    tables.append(Table(
        key="external_debt_service_schedule", section=44, en_file="Future_payments_schedule_eng.xlsx",
        hy_file="Future_payments_schedule.xlsx", sheet=1, layout="snapshot", frequency="quarterly", measure="value",
        unit="million_usd", unit_cell=(5, 10), unit_text=r"^mln usd$", en=schedule, hy=schedule))
    return tables


TABLES = [
    *[Table(key=f"exchange_rates/{frequency}/{measure}", section=227, en_file="8_Exchange_rates_eng.xls",
            hy_file="8_Exchange_rates_arm.xls", sheet=sheet, layout="rows", frequency=frequency, measure=measure,
            unit=None, amount_row=4, en=Layout(first=first, header_rows=(3,)),
            hy=Layout(first=first, header_rows=(hy_header,)), unit_text=unit_text)
      for sheet, frequency, measure, first, hy_header, unit_text in (
          (1, "monthly", "end_of_period", 6, 5, r"monthly end of period"),
          (2, "monthly", "period_average", 5, 3, r"monthly average"),
          (3, "annual", "end_of_period", 5, 3, r"annual end of period"),
          (4, "annual", "period_average", 5, 3, r"annual average"),
      )],
    _rows("bank_reference_rate", "10_bank_reference_rate_eng.xlsx", "10_bank_reference_rate_arm.xlsx", (4,), 5),
    _rows("deposit_rates", "11_Deposit_rates_eng.xlsx", "11_Deposit_rates_arm.xlsx", (4, 5, 6), 7),
    _rows("lending_rates", "12_Lending_rates_eng.xlsx", "12_Lending_rates_arm.xlsx", (3, 4, 5), 6),
    _rows("government_securities_yield", "13_Gov_securities_yield_eng.xlsx", "13_Gov_securities_yield_arm.xlsx",
          (4, 5), 6),
    Table(key="financial_market_rates", section=221, en_file="9_fin_market_eng.xlsx", hy_file="9_fin_market_arm.xlsx",
          sheet=1, layout="columns", frequency="monthly", measure="value", unit="percent", strip_footnotes=True,
          en=Layout(first=7, period_row=5, year_row=4), hy=Layout(first=5, period_row=4, year_row=3),
          unit_text=r"interest rates,\s*%",
          levels=(r"^(deposits|loans)$", r"^(short term|long term|mortgage loans|consumer loans)",
                  r"^(non financial corporations|households)$"),
          leaf_pattern=r"^(amd|fx)$"),
    Table(key="credit_organization_loan_rates", section=221, en_file="15_CO_loan_interest_rates_eng.xlsx",
          hy_file="15_CO_loan_interest_rates_arm.xlsx", sheet=1, layout="columns", frequency="monthly",
          measure="value", unit="percent", strip_footnotes=True,
          en=Layout(first=4, period_row=3), hy=Layout(first=5, period_row=4, year_row=3),
          levels=(r"^(amd|fx)$",), leaf_pattern=r"^(non financial corporations|households)$"),
    Table(key="deposit_and_lending_volumes_rates", section=221, en_file="14_Deposit_and_lending_rates_eng.xlsx",
          hy_file="14_Deposit_and_lending_rates_arm.xlsx", sheet=1, layout="blocks", frequency="monthly",
          measure="value", unit=None, en=Layout(first=3, period_col=2, label_col=1, first_col=2),
          hy=Layout(first=3, period_col=2, label_col=1, first_col=2), unit_text=r"\(thousand units\)",
          levels=(r"^(loans|deposits)$", r"^(non financial corporations|households)$"),
          leaf_pattern=r"^(amd|usd|eur)$"),
    *_gdp("gdp_production", 28, "GDPprod.a.Eng NACE 2_2008.xls", "GDPprod.a.Arm NACE 2_2008.xls", False),
    *_gdp("gdp_production", 28, "GDPprod.q.Eng.NACE_2008.xlsx", "GDPprod.q.Arm.NACE_2008.xlsx", True),
    *_gdp("gdp_expenditure", 297, "GDPexp.a.Eng_2008.xlsx", "GDPexp.a.Arm_2008.xlsx", False),
    *_gdp("gdp_expenditure", 297, "GDPexp.q.Eng_2008.xlsx", "GDPexp.q.Arm_2008.xlsx", True),
    *_transfers(),
    *_loans_by_sector(),
    Table(key="inflation_expectations/households", section=103, en_file="Infl_Exp_for_housholds_Eng.xlsx",
          hy_file="Infl_Exp_for_housholds_Arm.xlsx", sheet=1, layout="columns", frequency="quarterly",
          measure="share_of_total", unit="percent", en=Layout(first=2, period_row=3), hy=Layout(first=2, period_row=3),
          unit_text=r"% of total respondents", levels=(r"^table 1\.[12]\b",), leaf_pattern=r".",
          skip_rows=r"^(general price level|գների ընդհանուր մակարդակը)$"),
    # Section 307: historical GDP compiled under SNA 1993, kept apart from the current SNA 2008 tables.
    *_gdp("gdp_production_sna1993_nace11", 307, "GDPprod.a.Eng_NACE_1.1_1993.xls", "GDPprod.a.Arm NACE 1.1_1993.xls",
          False),
    *_gdp("gdp_production_sna1993_nace11", 307, "GDPprod.q.Eng_NACE_1.1_1993.xls", "GDPprod.q.Arm_NACE_1.1_1993.xls",
          True, ((4, 2008),)),
    *_gdp("gdp_production_sna1993_nace2", 307, "GDPprod.a.Eng_NACE_2_1993.xls", "GDPprod.a.Arm NACE 2_1993.xls", False),
    *_gdp("gdp_production_sna1993_nace2", 307, "GDPprod.q.Eng_NACE_2_1993.xls", "GDPprod.q.Arm.NACE_2_1993.xls", True,
          ((4, 2008),)),
    *_gdp("gdp_expenditure_sna1993", 307, "GDPexp.a.Eng_1993.xls", "GDPexp.a.Arm_1993.xls", False),
    *_gdp("gdp_expenditure_sna1993", 307, "GDPexp.q.Eng_1993.xls", "GDPexp.q.Arm_1993.xls", True,
          ((4, 2009), (5, 2010), (6, 2011))),
    *[Table(key=f"gdp_income_sna1993_{classification}/annual/{name}", section=307, en_file=en_file, hy_file=hy_file,
            sheet=sheet, layout="grouped", frequency="annual", measure=measure, unit=unit,
            en=Layout(first=7, period_row=3, header_rows=(4, 5, 6), label_col=2, code_col=1, first_col=3),
            hy=Layout(first=7 + shift, period_row=3 + shift, header_rows=(4 + shift, 5 + shift, 6 + shift),
                      label_col=2, code_col=1, first_col=3),
            unit_text=unit_text)
      for classification, en_file, hy_file, shift in (
          ("nace11", "GDP_Income.Eng_Nace_1.1.xls", "gdp_income_Nace_1.xls", 0),
          ("nace2", "GDP_Income.Eng_Nace_2.xls", "gdp_income_Nace_2.xls", 1),
      )
      for sheet, name, measure, unit, unit_text in (
          (1, "current_prices", "value", "million_amd", r"at current prices, million armenian dram"),
          (2, "structure", "share_of_total", "percent", r"percent as of gross value added"),
      )],
    *_loans_by_region(),
    *_rates_and_volumes(116, "bank_loan_portfolio", "Asset_eng.xlsx", "Asset_arm.xlsx"),
    *_rates_and_volumes(117, "term_deposits", "Liab_eng.xlsx", "Liab_arm.xlsx"),
    *_payment_cards(),
    *_investment_companies(),
    *_pension_funds(),
    *_transfer_totals(),
    *_reserves(),
    *_credit(),
    *_financial_system(),
]


@dataclass
class Series:
    position: int                    # source row (columns layout) or column (rows layout)
    path: list
    code: str | None = None
    unit: str | None = None
    measure: str | None = None       # overrides Table.measure (block tables mix volumes and rate statistics)
    scale: float = 1.0               # observation.scale_factor of every value
    values: dict = field(default_factory=dict)  # period end date -> (value, raw period, cell reference)
    files: dict = field(default_factory=dict)   # period end date -> source file, when not the table's file
    extra: dict = field(default_factory=dict)   # period end date -> [(file, value, raw period, reference)] of
                                                # other workbooks repeating the value (a copy of the current year)

    @property
    def label(self) -> str:
        return " / ".join(self.path)


# ----------------------------------------------------------------------------------------------- cells


class Grid:
    def __init__(self, rows):
        self.cells = {(row, col): (text, value, kind) for row, col, kind, text, value in rows}
        self.max_row = max((row for row, _ in self.cells), default=0)
        self.max_col = max((col for _, col in self.cells), default=0)

    def text(self, row: int, col: int) -> str | None:
        text, value, _ = self.cells.get((row, col), (None, None, None))
        if text is not None:
            return clean_text(text)
        if value is not None:
            return f"{value:g}"
        return None

    def raw(self, row: int, col: int):
        return self.cells.get((row, col), (None, None, None))

    def number(self, row: int, col: int) -> float | None:
        text, value, _ = self.raw(row, col)
        if value is not None:
            return float(value)
        return number(text)


def cell_ref(row: int, col: int) -> str:
    letters = ""
    while col:
        col, remainder = divmod(col - 1, 26)
        letters = chr(65 + remainder) + letters
    return f"{letters}{row}"


def period_end(year: int, month: int, frequency: str) -> date:
    if frequency == "annual":
        return date(year, 12, 31)
    if frequency == "quarterly":
        month = (month - 1) // 3 * 3 + 3
    return date(year, month, calendar.monthrange(year, month)[1])


class PeriodParser:
    """Parse period cells in order, carrying the year across month names without a year."""

    def __init__(self, frequency: str):
        self.frequency = frequency
        self.year = None
        self.month = None

    def __call__(self, text: str | None, value: float | None, year: int | None = None) -> date | None:
        if value is not None and text is None:
            if 1900 < value < 2100 and float(value).is_integer():
                return period_end(int(value), 12, "annual")
            if self.frequency == "quarterly" and 1900 < value < 2100:
                # Quarters written as numbers: 2011.1 is the first quarter of 2011.
                year = int(value)
                quarter = round((value - year) * 10)
                if 1 <= quarter <= 4 and abs(value - year - quarter / 10) < 1e-6:
                    return period_end(year, quarter * 3, "quarterly")
                return None
            if 20000 < value < 80000:  # Excel 1900 date serial
                parsed = date(1899, 12, 30) + timedelta(days=int(value))
                self.year, self.month = parsed.year, parsed.month
                return period_end(parsed.year, parsed.month, self.frequency)
            return None
        text = clean_text(text)
        if not text:
            return None
        text = re.sub(r"\s*թ\s*[.․]?\s*$", "", text)  # "31.03.2024թ․": the Armenian abbreviation of "year"
        if self.frequency == "quarterly" and (match := re.fullmatch(
                r"((?:19|20)\d{2})\s*թ?[.․]?\s*(առաջին|երկրորդ|երրորդ|չորրորդ)\s+եռամսյակ", text)):
            ordinal = ("առաջին", "երկրորդ", "երրորդ", "չորրորդ").index(match.group(2)) + 1
            return period_end(int(match.group(1)), ordinal * 3, "quarterly")  # "2025թ առաջին եռամսյակ"
        if match := re.fullmatch(r"((?:19|20)\d{2})", text):
            return period_end(int(match.group(1)), 12, "annual")
        if self.frequency == "quarterly" and (match := re.fullmatch(r"((?:19|20)\d{2})\.([1-4])", text)):
            return period_end(int(match.group(1)), int(match.group(2)) * 3, "quarterly")
        if match := re.fullmatch(r"((?:19|20)\d{2})\s*-?\s*(?:Q|Եռ)\s*([1-4])", text, re.IGNORECASE):
            return period_end(int(match.group(1)), int(match.group(2)) * 3, "quarterly")
        if self.frequency == "quarterly" and (match := re.fullmatch(r"(I|II|III|IV)\s*-\s*((?:19|20)\d{2})", text)):
            return period_end(int(match.group(2)), ROMAN_QUARTERS[match.group(1)] * 3, "quarterly")
        if match := re.fullmatch(r"(\d{1,2})([/.])(\d{1,2})[/.]((?:19|20)\d{2})", text):
            first, separator, month, parsed_year = (int(match.group(1)), match.group(2), int(match.group(3)),
                                                    int(match.group(4)))
            if not 1 <= month <= 12 and separator == "/" and 1 <= first <= 12:
                # A text date whose second number cannot be a month is month first, like the Excel dates
                # around it: the pension workbooks type "6/31/2026" for an impossible 31 June.
                month = first
            if 1 <= month <= 12:
                self.year, self.month = parsed_year, month
                return period_end(parsed_year, month, self.frequency)
            return None
        if self.frequency != "annual" and (match := re.fullmatch(r"((?:19|20)\d{2})\s*/\s*(\d{1,2})", text)):
            month = int(match.group(2))  # "2009/1": year and month
            if 1 <= month <= 12:
                self.year, self.month = int(match.group(1)), month
                return period_end(self.year, month, self.frequency)
            return None
        if self.frequency != "annual" and (match := re.fullmatch(r"(\d{1,2})\s*/\s*((?:19|20)\d{2})", text)):
            month = int(match.group(1))  # "10/2026": month and year
            if 1 <= month <= 12:
                self.year, self.month = int(match.group(2)), month
                return period_end(self.year, month, self.frequency)
            return None
        words = re.findall(r"[^\W\d_]+|\d{4}", text.casefold())
        month = next((month_number(word) for word in words if month_number(word)), None)
        if month is None:
            return None
        explicit = next((int(word) for word in words if word.isdigit()), None) or year
        if explicit is None and (match := re.match(r"^[^\W\d_]+\s*[-'’]\s*(\d{2})\b", text)):
            explicit = 2000 + int(match.group(1))  # "Dec-11 2": December 2011 (the 2 is a footnote)
        if explicit is None:
            if self.year is None:
                return None
            explicit = self.year + 1 if self.month is not None and month <= self.month else self.year
        self.year, self.month = explicit, month
        return period_end(explicit, month, self.frequency)


# --------------------------------------------------------------------------------------------- layouts


def clean_label(text: str | None, table: Table) -> str | None:
    text = clean_text(text)
    if not text or UNIT_MARKER.match(text):
        return None
    if table.strip_footnotes:
        text = re.sub(r"\s*\*+$", "", FOOTNOTE.sub("", text)).strip()
    return text or None


def is_year(text: str | None, value: float | None) -> bool:
    if text is None:
        return value is not None and float(value).is_integer() and 1900 < value < 2100
    return bool(re.fullmatch(r"(?:19|20)\d{2}", clean_text(text) or ""))


def cell_period(grid: Grid, cell: tuple, frequency: str) -> tuple[date, str] | None:
    """Date of a cell holding a date, or a title ending in one: "Table 2. ... (10/2026)"."""
    text, value, _ = grid.raw(*cell)
    if text is None:
        parsed = PeriodParser(frequency)(None, value) if value is not None else None
        return (parsed, f"{value:g}") if parsed else None
    for candidate in [*re.findall(r"\(([^()]*)\)", text), text]:
        if parsed := PeriodParser(frequency)(candidate, None):
            return parsed, clean_text(candidate)
    return None


def counted_months(grid: Grid, layout: Layout, table: Table) -> list[tuple[int, date, str]]:
    """Rows naming months without years, dated back from the date of the last row (layout.last_period_cell).

    Every row must name the month before the next one, so a missing or repeated month fails the table, and a
    year written next to a month name ("Հունվար 2025թ․", "Դեկտեմբեր 18", "Հունվար24 թ․") must be the counted year.
    """
    anchor = cell_period(grid, layout.last_period_cell, table.frequency)
    if anchor is None or table.frequency != "monthly":
        raise ValueError(f"No monthly date in {cell_ref(*layout.last_period_cell)} for the last row")
    rows = []
    for row in range(layout.first, last_row(grid, layout) + 1):
        text = clean_text(grid.raw(row, layout.period_col)[0])
        words = re.findall(r"[^\W\d_]+|\d{4}|\d{2}", (text or "").casefold())
        if words and (month := month_number(words[0])):
            year = next((int(word) for word in words if word.isdigit()), None)
            rows.append((row, month, year + 2000 if year is not None and year < 100 else year, text))
    year, month = anchor[0].year, anchor[0].month
    periods = []
    for row, named, written_year, text in reversed(rows):
        if named != month or written_year not in (None, year):
            raise ValueError(f"{cell_ref(row, layout.period_col)} names {text!r}, counting back from "
                             f"{anchor[1]} gives {month}/{year}")
        periods.append((row, period_end(year, month, "monthly"), text))
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return periods[::-1]


def rows_table(grid: Grid, layout: Layout, table: Table, english: bool) -> tuple[list[Series], int]:
    """Periods down layout.period_col; one series per value column."""
    parse = PeriodParser(table.frequency)
    above = layout.first - 1
    if above > max(layout.header_rows, default=0):
        text, value, _ = grid.raw(above, layout.period_col)
        # A year above a monthly table ends the annual table stacked over it (investment companies, section 72).
        if PeriodParser(table.frequency)(text, value) is not None and any(
                grid.number(above, col) is not None for col in range(layout.first_col, grid.max_col + 1)) and not (
                is_year(text, value) and table.frequency != "annual"):
            raise ValueError(f"Row {above} above the declared first data row holds a period with values")
    end = last_row(grid, layout)
    if layout.last_period_cell:
        periods = counted_months(grid, layout, table)
    else:
        periods = []
        fixes = dict(table.period_fixes)
        for row in range(layout.first, end + 1):
            text, value, _ = grid.raw(row, layout.period_col)
            parsed = parse(fixes.get(clean_text(text), text), value)
            if parsed is not None:
                periods.append((row, parsed, text if text is not None else f"{value:g}"))
    parsed_rows = {row for row, _, _ in periods}
    unparsed = sum(1 for row in range(layout.first, end + 1)
                   if row not in parsed_rows
                   and any(grid.number(row, col) is not None for col in range(layout.first_col, grid.max_col + 1)))
    series = []
    previous = {}
    declared = {(row, col): text for row, col, text in layout.header_cells}
    for col in range(layout.first_col, grid.max_col + 1):
        path = []
        for level, row in enumerate(layout.header_rows):
            label = clean_label(grid.text(row, col) or declared.get((row, col)), table)
            parent_starts = any(clean_label(grid.text(upper, col) or declared.get((upper, col)), table)
                                for upper in layout.header_rows[:level])
            if label is None and not parent_starts and col > layout.first_col:
                label = previous.get(row)
            previous[row] = label
            if label and (not path or path[-1] != label):
                path.append(label)
        if not path:
            continue
        if table.code_legend:
            first, last, code_col, name_col = table.code_legend
            legend = {series_meta.normalize(grid.text(row, code_col)): clean_text(grid.text(row, name_col))
                      for row in range(first, last + 1) if grid.text(row, code_col)}
            if name := legend.get(series_meta.normalize(path[-1])):
                path = [*path, name]
        item = Series(position=col, path=path)
        if table.amount_row and english:
            code = clean_text(grid.text(layout.header_rows[0], col))
            amount = grid.number(table.amount_row, col) or 1
            item.unit = series_meta.exchange_unit(code, int(amount))
            if code:
                item.path = [series_meta.CURRENCY_ALIASES.get(code.upper(), code.upper())]
        for row, parsed, raw_period in periods:
            value = grid.number(row, col)
            if value is not None:
                if parsed in item.values:
                    raise ValueError(f"Rows {item.values[parsed][2]} and {cell_ref(row, col)} give the same period")
                item.values[parsed] = (value, raw_period, cell_ref(row, col))
        if item.values:
            label_unit(table, item, english)
            series.append(item)
    return series, unparsed


def rows_sheets(connection, file: dict, table: Table, layout: Layout, english: bool) -> tuple[list[Series], int]:
    """rows_table over table.sheet and table.more_sheets, which continue its series over earlier periods.

    Series are joined by normalized label; a period on two sheets must have equal values. The pension workbook
    keeps June 2015 - June 2024 on a second sheet without the later "Shares" column.
    """
    series, unparsed = rows_table(load_grid(connection, file["file_id"], table.sheet), layout, table, english)
    by_label = {series_meta.normalize(item.label): item for item in series}
    for sheet in table.more_sheets:
        name = sheet_name(connection, file, sheet)
        more, count = rows_table(load_grid(connection, file["file_id"], sheet), layout, table, english)
        unparsed += count
        for item in more:
            target = by_label.get(series_meta.normalize(item.label))
            if target is None:
                raise ValueError(f"Sheet {name!r}: series {item.label!r} is not on sheet {table.sheet}")
            for period_date, (value, raw_period, ref) in item.values.items():
                if period_date in target.values:
                    if not equal(target.values[period_date][0], value):
                        raise ValueError(f"Sheet {name!r}: {item.label} {period_date} differs from sheet {table.sheet}")
                    continue
                target.values[period_date] = (value, raw_period, f"{name}!{ref}")
    return series, unparsed


def long_table(grid: Grid, layout: Layout, table: Table, english: bool) -> list[Series]:
    """One row per period, item and forecast horizon; one column per statistic (declared table.components).

    A series is item / horizon / statistic, dated by the period of the row (the survey quarter); the horizon is
    counted in quarters from that period, so a series follows the same distance ahead from survey to survey.
    """
    parse = PeriodParser(table.frequency)
    rows = []
    for row in range(layout.first, last_row(grid, layout) + 1):
        values = [grid.number(row, layout.first_col + offset) for offset in range(len(table.components))]
        if any(value is not None for value in values):
            label = clean_label(grid.text(row, layout.label_col), table)
            survey = parse(*grid.raw(row, layout.period_col)[:2])
            target = parse(*grid.raw(row, layout.horizon_col)[:2])
            if not label or survey is None or target is None:
                raise ValueError(f"Row {row} has values without an item, a period or a horizon")
            rows.append((row, label, survey, target, values))
    # The horizons of a survey and item start at the survey quarter. The English sheet 1d repeats the 2025
    # horizons for the 2026 survey, so horizons count from the first row of their survey and item.
    first = {}
    for row, label, survey, target, _ in rows:
        first.setdefault((series_meta.normalize(label), survey), target)
    shifted = {key for key, target in first.items() if target != key[1]}
    if shifted:
        log.warning("%s: horizons of %d survey items do not start at the survey quarter; counted from their first "
                    "row", table.key, len(shifted))
    if english:
        for offset, component in enumerate(table.components):
            found = series_meta.normalize(grid.text(layout.header_rows[0], layout.first_col + offset))
            if not re.search(component.header, found):
                raise ValueError(f"Header {found!r} does not match statistic {component.label_en}")
    series = {}
    for row, label, survey, target, values in rows:
        start = first[(series_meta.normalize(label), survey)]
        ahead = (target.year - start.year) * 4 + (target.month - start.month) // 3
        horizon = (("Survey quarter" if english else "Հարցման եռամսյակ") if ahead == 0 else
                   f"{ahead} quarter{'s' if ahead > 1 else ''} ahead" if english else f"{ahead} եռամսյակ առաջ")
        for offset, (component, value) in enumerate(zip(table.components, values, strict=True)):
            if value is None:
                continue
            key = (series_meta.normalize(label), ahead, offset)
            item = series.get(key)
            if item is None:
                item = Series(position=len(series) + 1,
                              path=[label, horizon, component.label_en if english else component.label_hy],
                              code=f"{ahead}/{offset}", measure=component.measure, scale=component.scale)
                label_unit(table, item, english)
                if component.measure == "standard_deviation" and item.unit == "percent":
                    item.unit = "percentage_point"
                series[key] = item
            if survey in item.values:
                raise ValueError(f"{cell_ref(row, layout.first_col + offset)} repeats {survey} for {item.label}")
            item.values[survey] = (value, grid.text(row, layout.period_col), cell_ref(row, layout.first_col + offset))
    return list(series.values())


def long_pairs(english: list[Series], armenian: list[Series]) -> dict[int, Series]:
    """Pair long-layout series by horizon and statistic, once their items are paired by equal values.

    A survey item of one language is the item of the other with which it shares the most equal values; series
    with few observations repeat the same values at other horizons, so they are not matched one by one.
    """
    def by_item(series):
        items = {}
        for item in series:
            items.setdefault(series_meta.normalize(item.path[0]), {})[item.code] = item
        return items
    def agreement(en_codes, hy_codes):
        return sum(equal(item.values[period][0], other.values[period][0])
                   for code, item in en_codes.items() if (other := hy_codes.get(code))
                   for period in item.values.keys() & other.values.keys())

    en_items, hy_items = by_item(english), by_item(armenian)
    item_pairs, used = {}, set()
    for en_item, en_codes in en_items.items():
        scores = {hy_item: agreement(en_codes, hy_codes) for hy_item, hy_codes in hy_items.items() if hy_item not in used}
        best = max(scores, key=scores.get, default=None)
        if best is not None and scores[best] > 0:
            item_pairs[en_item] = best
            used.add(best)
    pairs = {}
    for index, item in enumerate(english):
        hy_item = item_pairs.get(series_meta.normalize(item.path[0]))
        if hy_item and (other := hy_items[hy_item].get(item.code)):
            pairs[index] = other
    return pairs


def position_labels(english: list[Series], armenian: list[Series], pairs: dict, labels: dict) -> dict:
    """Armenian labels of rows that hold values only in English, when every value pair shares its source row."""
    if not pairs or any(english[index].position != other.position for index, other in pairs.items()):
        return pairs
    filled = dict(pairs)
    for index, item in enumerate(english):
        if index not in filled and (label := labels.get(item.position)):
            filled[index] = Series(position=item.position, path=[label])
    return filled


def armenian_history(english: list[Series], pairs: dict, hy_file: dict, hy_sheet: str) -> int:
    """Move the periods that the paired Armenian series give before the first English period into the English
    series, with the Armenian workbook as their source; return the number of values added.

    Every English series must have its Armenian pair, so that the earlier periods of one series are not stored
    without those of the others.
    """
    unpaired = [item.label for index, item in enumerate(english) if index not in pairs]
    if unpaired:
        raise ValueError(f"{len(unpaired)} English series have no Armenian pair for the earlier periods: "
                         f"{unpaired[0]!r}")
    start = min((min(item.values) for item in english if item.values), default=None)
    added = 0
    for index, item in enumerate(english):
        armenian = pairs[index]
        for period_date in sorted(key for key in armenian.values if start is None or key < start):
            value, raw_period, ref = armenian.values.pop(period_date)
            item.values[period_date] = (value, raw_period, ref if "!" in ref else f"{hy_sheet}!{ref}")
            item.files[period_date] = armenian.files.get(period_date, hy_file)
            if period_date in armenian.extra:
                item.extra[period_date] = armenian.extra.pop(period_date)
            added += 1
    return added


def label_unit(table: Table, item: Series, english: bool) -> None:
    """Unit and scale of a series from its top-level label (table.label_units) or its innermost column header
    (table.header_units); canonical labels must match one."""
    for rules, text in ((table.label_units, item.path[0].split(" / ", 1)[0]), (table.header_units, item.path[-1])):
        if not rules:
            continue
        for pattern, unit, *scale in rules:
            if re.search(pattern, series_meta.normalize(text)):
                item.unit, item.scale = unit, scale[0] if scale else 1.0
                return
        if english:
            raise ValueError(f"Label {item.label!r} matches no declared unit")


def column_periods(grid: Grid, layout: Layout, table: Table) -> dict:
    parse = PeriodParser(table.frequency)
    year = None
    periods = {}
    for col in range(layout.first_col, grid.max_col + 1):
        if layout.year_row:
            year_value = grid.number(layout.year_row, col)
            if year_value is not None and 1900 < year_value < 2100:
                year = int(year_value)
        text, value, _ = grid.raw(layout.period_row, col)
        parsed = parse(text, value, year if layout.year_row and text is not None else None)
        if parsed is not None:
            periods[col] = (parsed, text if text is not None else f"{value:g}")
    return periods


def last_row(grid: Grid, layout: Layout) -> int:
    return min(layout.last, grid.max_row) if layout.last else grid.max_row


def value_columns(grid: Grid, layout: Layout) -> list[int]:
    return [col for col in range(layout.first_col, grid.max_col + 1)
            if any(grid.number(row, col) is not None for row in range(layout.first, last_row(grid, layout) + 1))]


def has_row_values(grid: Grid, layout: Layout, row: int) -> bool:
    return any(grid.number(row, col) is not None for col in range(layout.first_col, grid.max_col + 1))


def leading_code(text: str) -> int:
    match = re.match(r"\s*(\d+)", text)
    if match is None:
        raise ValueError(f"Group label {text!r} has no leading code")
    return int(match.group(1))


def row_labels(grid: Grid, layout: Layout, table: Table) -> dict[int, str]:
    """Label of every labelled row of the table, from one label column or several joined by ' / '.

    With several label columns an empty outer cell inherits the label above (merged cells). With
    table.group_rows, the outer column names consecutive groups of that many value rows and the groups are
    named by the distinct outer labels sorted by their leading codes ("01. Yerevan", "02. Aragatsotn", ...),
    without the codes: the English loans-by-region sheet writes the region names one per row instead of one
    per group, so their position cannot be trusted while their codes and order can.
    """
    columns = layout.label_cols or (layout.label_col,)
    declared = {(row, col): text for row, col, text in layout.row_label_cells}
    parts, above = {}, [None] * len(columns)
    for row in range(layout.first, last_row(grid, layout) + 1):
        texts = [clean_label(grid.text(row, col) or declared.get((row, col)), table) for col in columns]
        if len(columns) > 1 and texts[-1]:
            texts = [text or (above[index] if index < len(columns) - 1 else None) for index, text in enumerate(texts)]
        if any(texts):
            parts[row] = texts
            above = texts
    if table.group_rows:
        value_rows = [row for row in parts if has_row_values(grid, layout, row)]
        names = sorted({parts[row][0] for row in value_rows if parts[row][0]}, key=leading_code)
        if len(names) * table.group_rows != len(value_rows):
            raise ValueError(f"{len(value_rows)} value rows do not form {len(names)} groups of {table.group_rows}")
        for index, row in enumerate(value_rows):
            parts[row][0] = re.sub(r"^\s*\d+\s*[.․]?\s*", "", names[index // table.group_rows])
    labels = {row: " / ".join(text for text in texts if text) for row, texts in parts.items()}
    if table.parent_rows:
        parent = None
        for row in sorted(labels):
            if re.search(table.parent_rows, series_meta.normalize(labels[row])):
                parent = labels[row]
            elif parent:
                labels[row] = f"{parent} / {labels[row]}"
    if table.child_rows:
        parent = None
        for row in sorted(labels):
            if not re.search(table.child_rows, series_meta.normalize(labels[row])):
                parent = labels[row]
            elif parent:
                labels[row] = f"{parent} / {labels[row]}"
    if table.code_parents and layout.code_col:
        # Item codes give the hierarchy: "1.2 VISA" under "1 Volume" is labelled "Volume / VISA". A code used
        # twice (the source numbers "of which ARCA-MIR" and "Magnetic stripe cards" both 1.1) keeps the first.
        by_code = {}
        for row in sorted(labels):
            code = (clean_text(grid.text(row, layout.code_col)) or "").replace("\u2024", ".").strip(".")  # "1․5"
            if code and "." in code and (parent := by_code.get(code.rsplit(".", 1)[0])):
                labels[row] = f"{parent} / {labels[row]}"
            if code:
                by_code.setdefault(code, labels[row])
    return labels


def structural_rows(grid: Grid, layout: Layout, table: Table) -> list[tuple[int, str, bool]]:
    """Label rows up to the last row with values: (row, label, has_values)."""
    rows = []
    labels = row_labels(grid, layout, table)
    for row in range(layout.first, last_row(grid, layout) + 1):
        label = labels.get(row)
        if not label or (table.skip_rows and re.search(table.skip_rows, series_meta.normalize(label))):
            continue
        rows.append((row, label, has_row_values(grid, layout, row)))
    while rows and not rows[-1][2]:
        rows.pop()
    return rows


def classify(rows: list[tuple[int, str, bool]], table: Table) -> list[tuple]:
    """Role of every structural row from the English labels: ("group", level), ("child",) or ("own",)."""
    roles = []
    for _, label, has_values in rows:
        text = series_meta.normalize(label)
        level = next((index for index, pattern in enumerate(table.levels) if re.search(pattern, text)), None)
        if level is not None:
            roles.append(("group", level))
        elif has_values and table.leaf_pattern and re.search(table.leaf_pattern, text):
            roles.append(("child",))
        else:
            roles.append(("own",))
    return roles


def columns_table(grid: Grid, layout: Layout, table: Table, periods: dict, roles: list | None):
    rows = structural_rows(grid, layout, table)
    if roles is None:
        roles = classify(rows, table)
    elif len(roles) != len(rows):
        log.warning("%s: Armenian table has %d structural rows, English %d; Armenian paths reduced to row labels",
                    table.key, len(rows), len(roles))
        roles = [("own",)] * len(rows)
    series = []
    stack = []
    for (row, label, has_values), role in zip(rows, roles, strict=True):
        if role[0] == "group":
            stack = stack[:role[1]] + [label]
            path = list(stack)
        elif role[0] == "child":
            path = stack + [label]
        else:
            stack = []
            path = [label]
        if not has_values:
            continue
        code = clean_text(grid.text(row, layout.code_col)) if layout.code_col else None
        item = Series(position=row, path=path, code=code)
        for col, (parsed, raw_period) in periods.items():
            value = grid.number(row, col)
            if value is not None:
                item.values[parsed] = (value, raw_period, cell_ref(row, col))
        if item.values:
            series.append(item)
    return series, roles


# Column offsets inside one maturity group of a block table: volume, then rate statistics.
BLOCK_STATS = (
    ("value", "volume", "sum", None),
    ("minimum", "minimum rate", "%", "min"),
    ("weighted_average", "weighted average rate", None, "aver"),
    ("maximum", "maximum rate", None, "max"),
    ("standard_deviation", "rate standard deviation", None, "stdev"),
)
BLOCK_UNITS = {"amd": "thousand_amd", "usd": "thousand_usd", "eur": "thousand_eur"}


def block_starts(grid: Grid, layout: Layout, table: Table) -> list[tuple[int, date, str]]:
    """Rows that hold only a period in layout.period_col: the first row of every block."""
    parse = PeriodParser(table.frequency)
    starts = []
    for row in range(layout.first, grid.max_row + 1):
        if grid.text(row, layout.label_col):
            continue
        text, value, _ = grid.raw(row, layout.period_col)
        if (text is None and value is None) or any(
                grid.number(row, col) is not None for col in range(layout.period_col + 1, grid.max_col + 1)):
            continue
        parsed = parse(text, value)
        if parsed is not None:
            starts.append((row, parsed, text if text is not None else f"{value:g}"))
    return starts


def blocks_table(grid: Grid, layout: Layout, table: Table, english: bool, roles: list | None):
    """One block per period: a period row, a maturity row, two statistic rows, then labelled data rows.

    Series are keyed by their position in the block structure (labelled row, maturity group, statistic), and
    labelled with the texts of the first block. Later blocks may spell or encode labels differently: one block of
    the Armenian workbook stores its row labels in legacy ArmSCII-8 encoding.
    """
    starts = block_starts(grid, layout, table)
    if not starts:
        raise ValueError("No period blocks found")
    ends = [row for row, _, _ in starts[1:]] + [grid.max_row + 1]
    series = {}
    names = None
    for (start, period_date, raw_period), end in zip(starts, ends, strict=True):
        maturity_row = next((row for row in range(start + 1, end) if grid.text(row, layout.first_col)), None)
        if maturity_row is None:
            raise ValueError(f"Block at row {start} has no maturity header")
        stat_rows = (maturity_row + 1, maturity_row + 2)
        groups = [col for col in range(layout.first_col, grid.max_col + 1) if grid.text(maturity_row, col)]
        maturities = [clean_label(grid.text(maturity_row, col), table) for col in groups]
        if english:
            for col in groups:
                found = [(grid.text(stat_rows[0], col + offset) or "").casefold() if top else
                         (grid.text(stat_rows[1], col + offset) or "").casefold()
                         for offset, (_, _, top, _) in enumerate(BLOCK_STATS)]
                expected = [top or bottom for _, _, top, bottom in BLOCK_STATS]
                if found != expected:
                    raise ValueError(f"Block at row {start}: unexpected statistic headers {found}")
            if names is not None and maturities != names["maturities"]:
                raise ValueError(f"Block at row {start}: maturities {maturities} differ from the first block")
        rows = []
        for row in range(stat_rows[1] + 1, end):
            label = clean_label(grid.text(row, layout.label_col), table)
            if not label or label.startswith(("*", "(")):
                continue
            has_values = any(grid.number(row, col) is not None for col in range(layout.first_col, grid.max_col + 1))
            rows.append((row, label, has_values))
        if roles is None:
            roles = classify(rows, table)
        elif len(roles) != len(rows):
            raise ValueError(f"Block at row {start} has {len(rows)} labelled rows, expected {len(roles)}")
        if len(groups) != len((names or {"groups": groups})["groups"]):
            raise ValueError(f"Block at row {start} has {len(groups)} maturity groups")
        if names is None:
            # Label texts of the first block name every series of the table.
            paths, stack = {}, []
            for index, ((_, label, _), role) in enumerate(zip(rows, roles, strict=True)):
                if role[0] == "group":
                    stack = stack[:role[1]] + [label]
                elif role[0] == "child":
                    paths[index] = (*stack, label)
            statistics = [english_label if english else (clean_label(grid.text(stat_rows[1], groups[0] + offset), table)
                                                         or clean_label(grid.text(stat_rows[0], groups[0] + offset), table))
                          for offset, (_, english_label, _, _) in enumerate(BLOCK_STATS)]
            names = {"paths": paths, "maturities": maturities, "groups": groups, "statistics": statistics}
        for index, (row, _, _) in enumerate(rows):
            if index not in names["paths"]:
                continue
            path = names["paths"][index]
            currency = series_meta.normalize(path[-1])
            for group_index, group in enumerate(groups):
                volume = grid.number(row, group)
                for offset, (measure, _, _, _) in enumerate(BLOCK_STATS):
                    col = group + offset
                    value = grid.number(row, col)
                    if value is None or (offset and not volume):
                        continue  # rates without any volume in the month are not observations
                    key = (index, group_index, offset)
                    item = series.get(key)
                    if item is None:
                        label = [*path, names["maturities"][group_index], names["statistics"][offset]]
                        item = Series(position=len(series) + 1, path=label, measure=measure,
                                      unit=BLOCK_UNITS.get(currency) if offset == 0 else
                                      "percentage_point" if measure == "standard_deviation" else "percent")
                        series[key] = item
                    item.values[period_date] = (value, raw_period, cell_ref(row, col))
    ordered = [series[key] for key in sorted(series)]
    for position, item in enumerate(ordered, 1):
        item.position = position
    return ordered, roles


def grouped_table(grid: Grid, layout: Layout, table: Table, english: bool) -> list[Series]:
    """Rows are items; every period heads a group of equally wide component columns (income-approach GDP)."""
    parse = PeriodParser(table.frequency)
    starts = []
    year = None
    for col in range(layout.first_col, grid.max_col + 1):
        if layout.year_row:
            year_value = grid.number(layout.year_row, col)
            if year_value is not None and 1900 < year_value < 2100:
                year = int(year_value)
        if table.group_width and (col - layout.first_col) % table.group_width:
            continue
        text, value, _ = grid.raw(layout.period_row, col)
        if text is None and value is None:
            continue
        parsed = parse(text, value, year if layout.year_row and text is not None else None)
        if parsed is None:
            if layout.period_row in layout.header_rows:
                continue  # a component header that shares the row with the period labels
            raise ValueError(f"Unrecognised period in {cell_ref(layout.period_row, col)}")
        raw_period = text if text is not None else f"{value:g}"
        starts.append((col, parsed, f"{year} {raw_period}" if layout.year_row and text is not None else raw_period))
    if len(starts) < 2:
        raise ValueError("Fewer than two period groups")
    width = starts[1][0] - starts[0][0]
    if any(right[0] - left[0] != width for left, right in pairwise(starts)):
        raise ValueError("Period groups have different widths")

    def components(start: int) -> list[list[str]]:
        paths, previous = [], {}
        for offset in range(width):
            col = start + offset
            path = []
            for level, row in enumerate(layout.header_rows):
                label = None if row == layout.period_row and offset == 0 else header(row, col)
                parent_starts = any(header(upper, col) for upper in layout.header_rows[:level]
                                    if not (upper == layout.period_row and offset == 0))
                if label is None and not parent_starts and offset:
                    label = previous.get(row)
                previous[row] = label
                if label and (not path or path[-1] != label):
                    path.append(label)
            paths.append(path)
        return paths

    def header(row: int, col: int) -> str | None:
        label = clean_label(grid.text(row, col), table)
        if label and table.ignore_headers and re.search(table.ignore_headers, series_meta.normalize(label)):
            return None
        return label

    if table.components:
        if width != len(table.components):
            raise ValueError(f"Period groups are {width} columns wide, {len(table.components)} components declared")
        if english:
            for start, _, _ in starts:
                for offset, component in enumerate(table.components):
                    found = series_meta.normalize(grid.text(layout.header_rows[-1], start + offset))
                    if not re.search(component.header, found):
                        raise ValueError(f"Header {found!r} in {cell_ref(layout.header_rows[-1], start + offset)} "
                                         f"does not match component {component.label_en}")
        names = [[component.label_en if english else component.label_hy] for component in table.components]
    else:
        names = components(starts[0][0])
        if english:
            for start, _, _ in starts[1:]:
                if components(start) != names:
                    raise ValueError(f"Column group at {cell_ref(layout.period_row, start)} has different component headers")
    series = {}
    labels = row_labels(grid, layout, table)
    for row in range(layout.first, last_row(grid, layout) + 1):
        label = labels.get(row)
        if not label:
            continue
        code = clean_text(grid.text(row, layout.code_col)) if layout.code_col else None
        for start, period_date, raw_period in starts:
            for offset in range(width):
                value = grid.number(row, start + offset)
                if value is None or (row, offset) in table.merged_cells:
                    continue
                item = series.get((row, offset))
                if item is None:
                    item = Series(position=0, path=[label, *names[offset]], code=code)
                    if table.components:
                        component = table.components[offset]
                        item.measure, item.unit, item.scale = component.measure, component.unit, component.scale
                    series[(row, offset)] = item
                item.values[period_date] = (value, raw_period, cell_ref(row, start + offset))
    ordered = [series[key] for key in sorted(series)]
    for position, item in enumerate(ordered, 1):
        item.position = position
    return ordered


def column_paths(grid: Grid, layout: Layout, table: Table, columns: list[int]) -> dict[int, list[str]]:
    """Header path of every column; an empty header cell continues the group to its left (merged cells)."""
    declared = {(row, col): text for row, col, text in layout.header_cells}

    def header(row: int, col: int) -> str | None:
        return clean_label(grid.text(row, col) or declared.get((row, col)), table)

    paths, previous = {}, {}
    for col in columns:
        path = []
        for level, row in enumerate(layout.header_rows):
            label = header(row, col)
            parent_starts = any(header(upper, col) for upper in layout.header_rows[:level])
            if label is None and not parent_starts and col > columns[0]:
                label = previous.get(row)
            previous[row] = label
            if label and (not path or path[-1] != label):
                path.append(label)
        paths[col] = path
    return paths


def cross_section(grid: Grid, layout: Layout, table: Table, english: bool, period_date: date, raw_period: str,
                  series: dict, sheet_title: str | None = None) -> None:
    """Add the values of a table of one period, rows items and columns a header path, to series keyed by labels.

    Keys are row and column labels, not positions, so a row or column added in a later period becomes a
    series of its own. The unit of a series may follow its top-level row label (table.label_units).
    """
    columns = value_columns(grid, layout)
    headers = column_paths(grid, layout, table, list(range(layout.first_col, max(columns, default=0) + 1)))
    for row, label in row_labels(grid, layout, table).items():
        for col in columns:
            value = grid.number(row, col)
            if value is None:
                continue
            ref = f"{sheet_title}!{cell_ref(row, col)}" if sheet_title else cell_ref(row, col)
            if not headers.get(col):
                raise ValueError(f"Value in {ref} has no column header")
            key = (series_meta.normalize(label), tuple(series_meta.normalize(text) for text in headers[col]))
            item = series.get(key)
            if item is None:
                item = Series(position=len(series) + 1, path=[label, *headers[col]])
                label_unit(table, item, english)
                series[key] = item
            if period_date in item.values:
                raise ValueError(f"{ref} repeats {period_date} for {item.label}")
            item.values[period_date] = (value, raw_period, ref)


def sheets_table(connection, file: dict, table: Table, layout: Layout) -> list[Series]:
    """One sheet per period, named like 'III - 2026', each a cross_section."""
    sheets = connection.execute("SELECT sheet_index, sheet_name FROM meta_sheet WHERE file_id = ? ORDER BY sheet_index",
                                [file["file_id"]]).fetchall()
    series = {}
    for sheet_index, sheet_title in sheets:
        if table.sheet_names and not re.search(table.sheet_names, sheet_title):
            continue
        grid = load_grid(connection, file["file_id"], sheet_index)
        found = (cell_period(grid, layout.period_cell, table.frequency) if layout.period_cell
                 else (PeriodParser(table.frequency)(sheet_title, None), sheet_title))
        if found is None or found[0] is None:
            raise ValueError(f"Sheet {sheet_title!r} of {file['original_filename']} has no period")
        cross_section(grid, layout, table, file["lang"] == table.source_lang, found[0], found[1], series, sheet_title)
    return list(series.values())


def snapshot_table(grid: Grid, layout: Layout, table: Table, english: bool) -> tuple[list[Series], date]:
    """A cross_section for the single date in layout.period_cell (the pension fund workbook of the last month)."""
    found = cell_period(grid, layout.period_cell, table.frequency)
    if found is None:
        raise ValueError(f"No date in {cell_ref(*layout.period_cell)}")
    series = {}
    cross_section(grid, layout, table, english, *found, series)
    return list(series.values()), found[0]


# ------------------------------------------------------------------------------------------- matching


def equal(left: float, right: float) -> bool:
    return abs(left - right) <= 1e-9 * max(1.0, abs(left), abs(right))


def match_armenian(english: list[Series], armenian: list[Series]) -> dict[int, Series]:
    """Pair series by equal values over common periods, in source order for ties."""
    pairs = {}
    used = set()

    def score(item: Series, candidate: Series) -> float:
        common = item.values.keys() & candidate.values.keys()
        if not common:
            return 0.0
        matches = sum(equal(item.values[key][0], candidate.values[key][0]) for key in common)
        # 95% equal values, or a single differing value in a short series: the difference is then
        # reported by the cross-language QC check instead of leaving the series without Armenian labels.
        return matches / len(common) if matches / len(common) >= 0.95 or (len(common) >= 5 and matches == len(common) - 1) \
            else matches / len(common) * 0.5

    def same_position(item: Series, candidate: Series) -> bool:
        # At the same position a long series may differ in a few revised periods (the Armenian card workbook
        # moved amounts between two columns in two quarters); the differences are then reported by QC.
        common = item.values.keys() & candidate.values.keys()
        matches = sum(equal(item.values[key][0], candidate.values[key][0]) for key in common)
        return score(item, candidate) >= 0.5 or (len(common) >= 20 and matches >= 0.9 * len(common))

    for index, item in enumerate(english):
        # Both lists follow the source order, so the series at the same index is checked first.
        if index < len(armenian) and index not in used and same_position(item, armenian[index]):
            pairs[index] = armenian[index]
            used.add(index)
            continue
        best, best_score = None, 0.0
        for candidate_index, candidate in enumerate(armenian):
            if candidate_index in used:
                continue
            candidate_score = score(item, candidate)
            if candidate_score > best_score + 1e-12:
                best, best_score = candidate_index, candidate_score
        if best is not None and best_score >= 0.5:
            pairs[index] = armenian[best]
            used.add(best)
    return pairs


# --------------------------------------------------------------------------------------------- build


DATED_TITLE = re.compile(r"\s*\((?:\d{1,2}[./]){0,2}\d{4}(?:/\d{4})?\)\s*$")


def title(grid: Grid, layout: Layout | None = None) -> str | None:
    rows = layout.title_rows if layout is not None else (1, 2)
    parts = [grid.text(row, col) for row in rows for col in range(1, 4)]
    if layout is not None and layout.title_cell:
        parts.append(grid.text(*layout.title_cell))
    if layout is not None and (layout.period_cell or layout.last_period_cell):
        # Tables of the last month name it in their titles ("(10/2026)"); the observations carry the date, and
        # an undated title keeps its reviewed translation from month to month.
        parts = [DATED_TITLE.sub("", part) if part else part for part in parts]
    return " — ".join(part for part in parts if part and not UNIT_MARKER.match(part)) or None


def load_grid(connection, file_id: str, sheet: int) -> Grid:
    return Grid(connection.execute(
        "SELECT row_num, col_num, cell_type, value_text, value_number FROM raw_xlsx_cell "
        "WHERE file_id = ? AND sheet_index = ?", [file_id, sheet]).fetchall())


def sheet_name(connection, file: dict | None, sheet: int) -> str | None:
    if file is None:
        return None
    row = connection.execute("SELECT sheet_name FROM meta_sheet WHERE file_id = ? AND sheet_index = ?",
                             [file["file_id"], sheet]).fetchone()
    return row[0] if row else None


def parse_table(connection, table: Table, en_file: dict, hy_file: dict | None, parser, files: dict | None = None) -> dict:
    en_sheet = sheet_name(connection, en_file, table.sheet)
    if en_sheet is None:
        raise ValueError(f"Sheet {table.sheet} missing in {en_file['file_id']}")
    hy_sheet = sheet_name(connection, hy_file, table.sheet)
    if hy_sheet is None:
        hy_file = None
    en_grid = load_grid(connection, en_file["file_id"], table.sheet)
    en_title = title(en_grid, table.en) or en_sheet  # a sheet without a title row is named by its sheet
    unit_source = en_grid.text(*table.unit_cell) if table.unit_cell else en_title
    if table.unit_text and not re.search(table.unit_text, series_meta.normalize(unit_source).replace("-", " ")):
        raise ValueError(f"Unit text {unit_source!r} does not confirm the declared unit ({table.unit_text})")
    hy_grid = load_grid(connection, hy_file["file_id"], table.sheet) if hy_file else None
    hy_series = []
    unparsed = 0
    hy_error = None
    aligned = None
    if table.layout == "template":
        from .reserve_template import read_template
        en_series, aligned = read_template(connection, table, files or {})
    elif table.layout == "grouped":
        en_series = grouped_table(en_grid, table.en, table, True)
    elif table.layout == "long":
        en_series = long_table(en_grid, table.en, table, True)
    elif table.layout == "sheets":
        en_series = sheets_table(connection, en_file, table, table.en)
    elif table.layout == "snapshot":
        en_series, en_date = snapshot_table(en_grid, table.en, table, True)
    elif table.layout == "blocks":
        en_series, roles = blocks_table(en_grid, table.en, table, True, None)
    elif table.layout == "rows":
        en_series, unparsed = (rows_sheets(connection, en_file, table, table.en, True) if table.more_sheets
                               else rows_table(en_grid, table.en, table, True))
    else:
        en_periods = column_periods(en_grid, table.en, table)
        unparsed = len(set(value_columns(en_grid, table.en)) - set(en_periods))
        en_series, roles = columns_table(en_grid, table.en, table, en_periods, None)
    try:
        if hy_grid is None or aligned is not None:
            pass
        elif table.layout == "grouped":
            hy_series = grouped_table(hy_grid, table.hy, table, False)
        elif table.layout == "long":
            hy_series = long_table(hy_grid, table.hy, table, False)
        elif table.layout == "sheets":
            hy_series = sheets_table(connection, hy_file, table, table.hy)
        elif table.layout == "snapshot":
            hy_series, hy_date = snapshot_table(hy_grid, table.hy, table, False)
            if hy_date != en_date:
                raise ValueError(f"Armenian table is dated {hy_date}, English {en_date}")
        elif table.layout == "blocks":
            hy_series, _ = blocks_table(hy_grid, table.hy, table, False, roles)
        elif table.layout == "rows":
            hy_series, _ = (rows_sheets(connection, hy_file, table, table.hy, False) if table.more_sheets
                            else rows_table(hy_grid, table.hy, table, False))
        else:
            hy_periods = column_periods(hy_grid, table.hy, table)
            hy_columns = value_columns(hy_grid, table.hy)
            en_columns = [col for col in value_columns(en_grid, table.en) if col in en_periods]
            if len(hy_periods) < 0.9 * len(hy_columns) and len(hy_columns) == len(en_columns):
                # Single-letter Armenian month headers: align value columns by order with the English table.
                hy_periods = {hy_col: en_periods[en_col] for hy_col, en_col in zip(hy_columns, en_columns, strict=True)}
            hy_series, _ = columns_table(hy_grid, table.hy, table, hy_periods, roles)
    except (ValueError, KeyError, IndexError) as error:
        # The Armenian workbook only supplies labels and a value cross-check; keep the English series.
        hy_series, hy_error = [], f"Armenian workbook not used: {error}"
        log.warning("%s: %s", table.key, hy_error)
    if unparsed:
        raise ValueError(f"{unparsed} value rows or columns have an unrecognised period")
    for item in en_series:
        if item.unit is None:
            label_unit(table, item, True)  # declared units by label or column header, in every layout
    if aligned is not None:
        pairs = {index: item for index, item in enumerate(aligned) if item is not None}
    elif table.layout == "long":
        pairs = long_pairs(en_series, hy_series)
    else:
        pairs = match_armenian(en_series, hy_series)
        if table.layout == "columns" and hy_grid is not None and hy_series and not table.levels:
            pairs = position_labels(en_series, hy_series, pairs, row_labels(hy_grid, table.hy, table))
    if table.hy_history and hy_series:
        try:
            added = armenian_history(en_series, pairs, hy_file, hy_sheet)
            log.info("%s: %d earlier values from the Armenian workbook", table.key, added)
        except ValueError as error:
            hy_error = f"Armenian history not added: {error}"
            log.warning("%s: %s", table.key, hy_error)
    dataset_id = f"cba_{table.section}"
    armenian_only = table.source_lang == "hy"
    if armenian_only:
        # Only the Armenian workbook exists: its labels are the source text, translated by reviewed overrides.
        hy_title, hy_sheet = en_title, en_sheet
        en_title = parser.translated(hy_title, "en")
        pairs = {index: item for index, item in enumerate(en_series)}
    else:
        hy_title = (title(hy_grid, table.hy) or hy_sheet) if hy_grid is not None else None
    if table.title_text:
        en_title, hy_title = table.title_text
    parser.register_text("table_title", f"workbook/{table.key}", hy_title, None if armenian_only else en_title)
    occurrences = {}
    new_series, new_observations, new_sources = [], [], []
    for index, item in enumerate(en_series):
        armenian = pairs.get(index)
        label_hy = armenian.label if armenian else None
        identity = series_meta.normalize(item.label)
        occurrences[identity] = occurrences.get(identity, 0) + 1
        series_id = series_meta.series_id(table.section, table.frequency, item.measure or table.measure, table.key,
                                          item.label, occurrences[identity])
        label_en = parser.translated(label_hy, "en") or label_hy if armenian_only else item.label
        if not armenian_only and contains_armenian(label_en) and not re.search(r"[A-Za-z]", label_en):
            # The English workbook repeats the Armenian text in a few tables: use the reviewed English translation.
            label_en = parser.translated(label_hy or label_en, "en") or label_en
        text_id = parser.register_text("series_label", f"workbook/{table.key}/{item.position}", label_hy,
                                       None if armenian_only or label_en != item.label else item.label)
        unit = item.unit or table.unit
        measure = item.measure or table.measure
        position = (f"column {cell_ref(1, item.position)[:-1]}" if table.layout == "rows"
                    else f"series {item.position} of the period blocks" if table.layout == "blocks"
                    else f"series {item.position} of the period column groups" if table.layout == "grouped"
                    else f"series {item.position} of the period sheets" if table.layout == "sheets"
                    else f"series {item.position} of the table" if table.layout == "snapshot"
                    else f"series {item.position} of the monthly template sheets" if table.layout == "template"
                    else f"series {item.position} of the survey rows" if table.layout == "long"
                    else f"row {item.position}")
        new_series.append({
            "series_id": series_id, "dataset_id": dataset_id, "source_kind": "workbook", "table_key": table.key,
            "table_label_ru": parser.translated(hy_title, "ru"),
            "source_file_id": en_file["file_id"], "frequency": table.frequency, "measure_code": measure,
            "unit_code": unit, "unit_basis": table.unit_basis,
            "unit_note": table.unit_note or f"Stated in workbook {en_file['original_filename']}, sheet '{en_sheet}'",
            "table_index": table.block or table.sheet, "row_index": item.position,
            "label_hy": label_hy, "label_en": label_en, "label_ru": parser.translated(label_hy, "ru"),
            "label_text_id": text_id, "table_label_hy": hy_title, "table_label_en": en_title,
            "source_metadata": json.dumps({"table": table.key, "file": en_file["original_filename"],
                                           "sheet": en_sheet, "position": position, "code": item.code},
                                          ensure_ascii=False),
        })
        records = []
        for period_date in sorted(item.values):
            value, raw_period, ref = item.values[period_date]
            period_label = period_date.isoformat()
            observation_id = stable_id("observation", series_id, period_label)
            records.append({"observation_id": observation_id, "series_id": series_id,
                            **period(period_label, table.frequency), "value": value, "scale_factor": item.scale})
            source_file = item.files.get(period_date, en_file)
            new_sources.append({
                "observation_id": observation_id, "file_id": source_file["file_id"], "lang": source_file["lang"],
                "format": source_file["format"], "source_section": ref if "!" in ref else f"{en_sheet}!{ref}",
                "source_label": item.label if source_file["lang"] == "en" else label_hy,
                "source_period": raw_period, "source_value": value, "source_value_text": f"{value!r}",
                "value_difference": 0.0,
            })
            copies = [(file, copy, copy_period, copy_ref, item.label if file["lang"] == "en" else label_hy)
                      for file, copy, copy_period, copy_ref in item.extra.get(period_date, ())]
            if armenian is not None and armenian is not item and period_date in armenian.values:
                hy_value, hy_period, hy_ref = armenian.values[period_date]
                copies.append((armenian.files.get(period_date, hy_file), hy_value, hy_period,
                               hy_ref if "!" in hy_ref else f"{hy_sheet}!{hy_ref}", label_hy))
                copies += [(file, copy, copy_period, copy_ref, label_hy)
                           for file, copy, copy_period, copy_ref in armenian.extra.get(period_date, ())]
            for file, copy, copy_period, copy_ref, copy_label in copies:
                new_sources.append({
                    "observation_id": observation_id, "file_id": file["file_id"], "lang": file["lang"],
                    "format": file["format"], "source_section": copy_ref, "source_label": copy_label,
                    "source_period": copy_period, "source_value": copy, "source_value_text": f"{copy!r}",
                    "value_difference": copy - value,
                })
        statuses = series_meta.edge_zero_status([record["value"] for record in records])
        for record, status in zip(records, statuses, strict=True):
            record["value_status"] = status
        new_observations.extend(records)
    parser.series.extend(new_series)
    parser.observations.extend(new_observations)
    parser.sources.extend(new_sources)
    return {"series": len(new_series), "observations": len(new_observations), "hy_matched": len(pairs),
            "error": hy_error}


def parse_workbooks(connection, files: list[dict], parser) -> list[dict]:
    """Normalize every declared workbook table; return one meta_workbook_table record per table."""
    by_name = {(row["lang"], row["original_filename"]): row for row in files
               if row["status"] == "ok" and row["file_kind"] == "linked_document"}
    results = []
    for table in TABLES:
        en_file = by_name.get((table.source_lang, table.en_file))
        hy_file = by_name.get(("hy", table.hy_file)) if table.hy_file else None
        armenian_only = table.source_lang == "hy"
        record = {"table_key": table.key, "section_id": table.section, "sheet_index": table.sheet,
                  "en_file_id": en_file["file_id"] if en_file and not armenian_only else None,
                  "hy_file_id": (en_file if armenian_only else hy_file or {}).get("file_id"),
                  "series": 0, "observations": 0, "hy_matched": 0, "status": "ok", "error": None}
        if en_file is None:
            record.update(status="missing", error=f"Workbook {table.en_file} was not collected")
        else:
            try:
                record.update(parse_table(connection, table, en_file, hy_file, parser, by_name))
                if record["series"] == 0:
                    record.update(status="error", error="No series with values")
            except (ValueError, KeyError, IndexError) as error:
                record.update(status="error", error=str(error))
        if record["status"] != "ok":
            log.error("Workbook table %s: %s", table.key, record["error"])
        else:
            log.info("Workbook table %s: %d series, %d observations, %d Armenian matches", table.key,
                     record["series"], record["observations"], record["hy_matched"])
        results.append(record)
    return results
