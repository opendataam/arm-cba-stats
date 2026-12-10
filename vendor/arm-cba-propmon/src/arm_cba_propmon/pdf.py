import re

from pypdf import PdfReader

from .utils import clean_text, stable_id


def significant_units(text: str) -> list[str]:
    units = []
    for block in re.split(r"\n\s*\n", text):
        value = clean_text(block)
        if len(value) < 20 or not re.search(r"[A-Za-zԱ-֏]", value):
            continue
        quarters = len(re.findall(r"\b20\d{2}Q[1-4]\b", value))
        numeric_lines = sum(bool(re.fullmatch(r"[\d\s.,%+-]+", line.strip())) for line in block.splitlines())
        if quarters > 6 or numeric_lines > 12:
            continue
        units.append(value)
    return units


def unit_kind(value: str, page_number: int) -> str:
    lower = value.casefold()
    if page_number == 1:
        return "title"
    if lower.startswith(("graph ", "գծապատկեր", "figure ", "նկար ")):
        return "chart_caption"
    if lower.startswith(("table ", "աղյուսակ ")):
        return "table"
    if lower.startswith(("source:", "աղբյուր", "note.", "նշում")):
        return "source_note"
    return "narrative"


def read_pdf(path, file_id: str, source_lang: str):
    reader = PdfReader(path)
    pages = []
    links = []
    text_units = []
    for page_number, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        page_links = []
        for reference in page.get("/Annots", []):
            annotation = reference.get_object()
            action = annotation.get("/A", {})
            url = action.get("/URI") if action else None
            if url:
                page_links.append({
                    "file_id": file_id,
                    "page_number": page_number,
                    "link_index": len(page_links) + 1,
                    "url": str(url),
                    "rectangle": str(annotation.get("/Rect", "")),
                })
        pages.append({
            "file_id": file_id,
            "page_number": page_number,
            "raw_text": text,
            "n_chars": len(text),
            "n_links": len(page_links),
        })
        links.extend(page_links)
        if source_lang == "hy":
            for unit_index, value in enumerate(significant_units(text), 1):
                text_id = stable_id("text", f"{file_id}|{page_number}|{unit_index}|{value}")
                text_units.append({
                    "text_id": text_id,
                    "file_id": file_id,
                    "page_number": page_number,
                    "unit_index": unit_index,
                    "unit_kind": unit_kind(value, page_number),
                    "text_hy": value,
                    "text_en": None,
                    "text_ru": None,
                    "translation_status": "pending",
                })
    return {"pages": pages, "links": links, "text_units": text_units}


def methodology_weights(text: str, file_id: str) -> list[dict]:
    normalized = clean_text(text)
    definitions = (
        ("RPPI", "index_residential_am"),
        ("Apartments", "index_apartment_am"),
        ("Outside Yerevan", "index_apartment_outside_yerevan"),
        ("Yerevan", "index_apartment_yer"),
        ("Yerevan- East", "index_apartment_yer_east"),
        ("Yerevan-Center", "index_apartment_yer_center"),
        ("Yerevan-West", "index_apartment_yer_west"),
        ("Yerevan-North", "index_apartment_yer_north"),
        ("Yerevan-South", "index_apartment_yer_south"),
        ("Individual Houses", "index_house_am"),
    )
    year_match = re.search(r"Figure 2\. Weights for (20\d{2})", normalized)
    if not year_match:
        raise ValueError("Cannot identify the methodology weight year")
    weight_year = int(year_match.group(1))
    figure = normalized.split("Figure 2. Weights for", 1)[-1]
    records = []
    position = 0
    for label, series_id in definitions:
        match = re.search(re.escape(label) + r"\s+(\d+(?:\.\d+)?)%", figure[position:])
        if not match:
            raise ValueError(f"Cannot extract methodology weight {label!r}")
        records.append({
            "file_id": file_id,
            "weight_year": weight_year,
            "series_id": series_id,
            "weight_fraction": float(match.group(1)) / 100,
            "source_page": 6,
        })
        position += match.end()
    return records
