"""REPO market operations (section 288) as a tidy operation table.

The REPO workbook is not a time series: every row aggregates the operations of one day by currency, security
type, the two counterparty types and the term. It is therefore stored as repo_operation, one row per source row,
and v_repo_daily derives daily totals and turnover-weighted rates by currency.

The workbook states no unit for its amounts. USD, EUR and RUB operations have the same magnitude as AMD
operations (tens of millions to hundreds of billions), so all amounts are AMD equivalents. Rates are stored in
Excel as fractions formatted as percentages (0.073 is shown as 7.3%) and are kept here in percent.
"""

import logging
from datetime import date, timedelta

from .utils import clean_text, stable_id

log = logging.getLogger(__name__)

EN_FILE = "2.2 REPO_Time_series_eng.xlsx"
HY_FILE = "2.1 REPO_Time_series_arm.xls"
EN_HEADERS = ("date", "iso code", "security type", "side 1", "side 2", "nominal value", "turnover value", "quantity",
              "number of days", "weighted average", "maximum", "minimum")
RU = {
    "government securitiesof RA (without eurobonds)": "государственные ценные бумаги РА (без еврооблигаций)",
    "Corporate bonds": "корпоративные облигации",
    "government eurobonds of RA": "государственные еврооблигации РА",
    "Bank": "банк", "Fund": "фонд", "resident": "резидент", "Non resident": "нерезидент",
    "Investment Organization": "инвестиционная организация", "Asset Manager": "управляющий активами",
    "Credit Organization": "кредитная организация", "Insurance Organization": "страховая организация",
}


def excel_date(value: float | None) -> date | None:
    return date(1899, 12, 30) + timedelta(days=int(value)) if value and 20000 < value < 80000 else None


def load_rows(connection, file_id: str) -> dict[int, dict[int, tuple]]:
    rows = {}
    for row, col, text, value in connection.execute(
            "SELECT row_num, col_num, value_text, value_number FROM raw_xlsx_cell WHERE file_id = ? AND sheet_index = 1",
            [file_id]).fetchall():
        rows.setdefault(row, {})[col] = (clean_text(text), value)
    return rows


def key(operation_date, currency, nominal, turnover, deals, days) -> tuple:
    return operation_date, currency, round(nominal or 0, 2), round(turnover or 0, 2), int(deals or 0), int(days or 0)


def parse_repo(connection, files: list[dict]) -> tuple[list[dict], str | None]:
    """Return (operation records, error). A missing or changed workbook is reported, never guessed."""
    by_name = {(row["lang"], row["original_filename"]): row for row in files
               if row["status"] == "ok" and row["file_kind"] == "linked_document"}
    en_file, hy_file = by_name.get(("en", EN_FILE)), by_name.get(("hy", HY_FILE))
    if en_file is None:
        return [], f"English workbook {EN_FILE} was not collected"
    en_rows = load_rows(connection, en_file["file_id"])
    headers = tuple((en_rows.get(1, {}).get(col, (None, None))[0] or "").casefold() for col in range(1, 13))
    if not all(header.startswith(expected) for header, expected in zip(headers, EN_HEADERS, strict=True)):
        return [], f"Unexpected REPO header {headers}"
    armenian = {}
    if hy_file is not None:
        for row, cells in sorted(load_rows(connection, hy_file["file_id"]).items()):
            values = {col: value for col, (_, value) in cells.items()}
            operation_date = excel_date(values.get(1))
            if operation_date is None:
                continue
            armenian.setdefault(key(operation_date, cells.get(2, (None,))[0], values.get(5), values.get(6),
                                    values.get(7), values.get(8)), []).append((row, cells))
    records, occurrences = [], {}
    for row, cells in sorted(en_rows.items()):
        texts = {col: text for col, (text, _) in cells.items()}
        values = {col: value for col, (_, value) in cells.items()}
        operation_date = excel_date(values.get(1))
        if row == 1 or operation_date is None:
            continue
        currency, security, side_1, side_2 = texts.get(2), texts.get(3), texts.get(4), texts.get(5)
        identity = (operation_date, currency, security, side_1, side_2, values.get(9))
        occurrences[identity] = occurrences.get(identity, 0) + 1
        record = {
            "operation_id": stable_id("repo", *identity, occurrences[identity]),
            "operation_date": operation_date, "currency": currency,
            "security_type": security, "security_type_ru": RU.get(security),
            "counterparty_1": side_1, "counterparty_1_ru": RU.get(side_1),
            "counterparty_2": side_2, "counterparty_2_ru": RU.get(side_2),
            "term_days": int(values[9]) if values.get(9) is not None else None,
            "nominal_value": values.get(6), "turnover_value": values.get(7),
            "deals": int(values[8]) if values.get(8) is not None else None,
            "rate_weighted_average": values[10] * 100 if values.get(10) is not None else None,
            "rate_maximum": values[11] * 100 if values.get(11) is not None else None,
            "rate_minimum": values[12] * 100 if values.get(12) is not None else None,
            "file_id": en_file["file_id"], "source_row": row,
            "hy_file_id": None, "hy_source_row": None, "security_type_hy": None, "counterparties_hy": None,
            "hy_rate_difference": None,
        }
        candidates = armenian.get(key(operation_date, currency, values.get(6), values.get(7), values.get(8),
                                      values.get(9)))
        if candidates:
            hy_row, hy_cells = candidates.pop(0)
            hy_values = {col: value for col, (_, value) in hy_cells.items()}
            rates = [(values.get(col), hy_values.get(col - 1)) for col in (10, 11, 12)]
            record.update(hy_file_id=hy_file["file_id"], hy_source_row=hy_row,
                          security_type_hy=hy_cells.get(3, (None,))[0], counterparties_hy=hy_cells.get(4, (None,))[0],
                          hy_rate_difference=max(abs((en or 0) - (hy or 0)) * 100 for en, hy in rates))
        records.append(record)
    log.info("REPO: %d operation records, %d matched to the Armenian workbook", len(records),
             sum(record["hy_source_row"] is not None for record in records))
    return records, None
