import re

from pypdf import PdfReader

from .utils import clean_text


def significant_units(text: str) -> list[str]:
    units = []
    for block in re.split(r"\n\s*\n|(?<=[.!?։])\s+(?=[Ա-֏A-Z])", text):
        value = clean_text(block)
        if not value or len(value) < 12 or not re.search(r"[A-Za-zԱ-֏]", value):
            continue
        numeric_lines = sum(bool(re.fullmatch(r"[\d\s.,%+\-–—]+", line.strip())) for line in block.splitlines())
        if numeric_lines > 12:
            continue
        units.append(value)
    return units


def read_pdf(path, file_id: str):
    reader = PdfReader(path)
    pages = []
    links = []
    for page_number, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        page_links = []
        for reference in page.get("/Annots", []):
            annotation = reference.get_object()
            action = annotation.get("/A", {})
            url = action.get("/URI") if action else None
            if url:
                page_links.append({
                    "file_id": file_id, "page_number": page_number,
                    "link_index": len(page_links) + 1, "url": str(url),
                    "rectangle": str(annotation.get("/Rect", "")),
                })
        pages.append({
            "file_id": file_id, "page_number": page_number, "raw_text": text,
            "n_chars": len(text), "n_links": len(page_links),
        })
        links.extend(page_links)
    return {"pages": pages, "links": links}
