import csv
import logging
import re

from . import config
from .translations import LMStudioTranslator
from .utils import contains_armenian, sha256_bytes

log = logging.getLogger(__name__)
PATH = config.TRANSLATIONS_DIR / "prose.csv"
FIELDS = ("source_lang", "target_lang", "text_hash", "source_text", "target_text", "model", "route")
GLOSSARY = {
    "ru": {
        "Dataset ID": "Идентификатор набора данных", "Section": "Раздел",
        "English title": "Название на английском", "Armenian title": "Название на армянском",
        "Russian title": "Название на русском", "Observations": "Наблюдения", "First": "Начало", "Last": "Конец",
        "File ID": "Идентификатор файла", "Language": "Язык", "Kind": "Тип", "Format": "Формат",
        "Status": "Статус", "Bytes": "Байты", "SHA-256 prefix": "Префикс SHA-256", "URL": "URL",
        "Requested URL": "Исходный URL", "Check": "Проверка", "Details": "Подробности",
        "Metric": "Показатель", "Count": "Количество", "Object": "Объект", "Contents": "Содержимое",
        "Column": "Столбец", "Type": "Тип", "Nullable": "Допускает NULL", "Description": "Описание",
    },
    "hy": {
        "Dataset ID": "Տվյալների հավաքածուի ID", "Section": "Բաժին",
        "English title": "Անվանումը անգլերենով", "Armenian title": "Անվանումը հայերենով",
        "Russian title": "Անվանումը ռուսերենով", "Observations": "Դիտարկումներ", "First": "Առաջին", "Last": "Վերջին",
        "File ID": "Ֆայլի ID", "Language": "Լեզու", "Kind": "Տեսակ", "Format": "Ձևաչափ",
        "Status": "Կարգավիճակ", "Bytes": "Բայթեր", "SHA-256 prefix": "SHA-256 նախածանց", "URL": "URL",
        "Requested URL": "Հարցման URL", "Check": "Ստուգում", "Details": "Մանրամասներ",
        "Metric": "Ցուցանիշ", "Count": "Քանակ", "Object": "Օբյեկտ", "Contents": "Բովանդակություն",
        "Column": "Սյուն", "Type": "Տեսակ", "Nullable": "Թույլ է NULL", "Description": "Նկարագրություն",
    },
}


INSTRUCTION_PREFIXES = (
    "Դուք պրոֆեսիոնալ", "Պիտանի է", "Համոզվեք, որ միայն թարգմանությունը", "You are a professional", "Produce only",
    "Вы профессиональный", "Допустим только сам перевод", "Прошу перевести", "Вот перевод", "Только перевод",
    "Մասնագիտական անգլերենից", "Մասնագիտական ռուսերենից", "Պետք է միայն թարգմանությունը",
)


def drop_instructions(text: str) -> str:
    """Remove paragraphs in which the model repeats its instructions instead of translating."""
    blocks = [block for block in re.split(r"\n\s*\n", text) if not block.strip().startswith(INSTRUCTION_PREFIXES)]
    return "\n\n".join(blocks)


class ProseTranslator:
    def __init__(self):
        self.records = {}
        if PATH.exists():
            with PATH.open(encoding="utf-8", newline="") as stream:
                for record in csv.DictReader(stream):
                    key = (record["source_lang"], record["target_lang"], record["source_text"])
                    self.records[key] = record
        self.translator = None

    def save(self):
        PATH.parent.mkdir(parents=True, exist_ok=True)
        temporary = PATH.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            for key in sorted(self.records):
                writer.writerow(self.records[key])
        temporary.replace(PATH)

    def translate(self, text: str, target_lang: str, source_lang: str = "en") -> str:
        if source_lang == target_lang or not text.strip():
            return text
        key = (source_lang, target_lang, text)
        if source_lang == "en" and text in GLOSSARY.get(target_lang, {}):
            return GLOSSARY[target_lang][text]
        if key in self.records:
            return self.records[key]["target_text"]
        if self.translator is None:
            self.translator = LMStudioTranslator()
        route = "direct"
        try:
            target = self.translator.translate(text, source_lang, target_lang, preserve_format=True,
                                               attempts=2 if len(text) < 200 else 1)
        except RuntimeError:
            if source_lang != "en" or target_lang not in ("hy", "ru"):
                raise
            try:
                target = self.translator.translate(text, source_lang, target_lang, preserve_format=True, attempts=3)
                route = "direct_retry"
            except RuntimeError:
                bridge = "ru" if target_lang == "hy" else "hy"
                bridge_text = self.translator.translate(text, "en", bridge, preserve_format=True)
                target = self.translator.translate(bridge_text, bridge, target_lang, preserve_format=True)
                route = f"en_{bridge}_{target_lang}"
            log.warning("Used TranslateGemma %s fallback for %s", route, text[:100])
        self.records[key] = {
            "source_lang": source_lang, "target_lang": target_lang,
            "text_hash": sha256_bytes(text.encode("utf-8")), "source_text": text,
            "target_text": target, "model": self.translator.model, "route": route,
        }
        self.save()
        return target

    def markdown_section(self, section: str, target_lang: str) -> str:
        leading = section[: len(section) - len(section.lstrip())]
        trailing = section[len(section.rstrip()):]
        source = section.strip()
        if not re.search(r"[A-Za-z]", source):
            return section
        pieces = re.split(r"(```.*?```)", source, flags=re.DOTALL)
        translated_parts = []
        for index in range(0, len(pieces), 2):
            narrative = pieces[index]
            fence = pieces[index + 1] if index + 1 < len(pieces) else ""
            if not narrative.strip() and not fence:
                continue
            if not fence:
                translated_parts.append(self.translate(narrative, target_lang) if narrative.strip() else narrative)
                continue
            if not narrative.strip():
                translated_parts.append(fence)
                continue
            translated = self.translate(narrative, target_lang) + "\n\n" + fence
            translated_parts.append(translated)
        translated = "\n\n".join(part.strip() for part in translated_parts if part.strip())
        translated = drop_instructions(translated)
        source_urls = re.findall(r"\[[^\]]+\]\(([^)]+)\)", source)
        target_links = list(re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", translated))
        for index in range(len(target_links) - 1, -1, -1):
            if index < len(source_urls):
                match = target_links[index]
                start, end = match.span(2)
                translated = translated[:start] + source_urls[index] + translated[end:]
        if source.startswith("#"):
            source_lines = source.splitlines()
            translated_lines = translated.splitlines()
            if translated_lines:
                first = translated_lines[0]
                missing_script = ((target_lang == "ru" and not re.search(r"[А-Яа-яЁё]", first))
                                  or (target_lang == "hy" and not contains_armenian(first)))
                technical = re.fullmatch(r"#{1,6}\s*`?[a-z][a-z0-9_]*`?", source_lines[0])
                if technical:
                    translated_lines[0] = source_lines[0]
                elif not first.lstrip().startswith("#"):
                    # The model dropped the heading line: restore it instead of promoting body text.
                    translated_lines[0:0] = [drop_instructions(self.translate(source_lines[0], target_lang)), ""]
                elif missing_script:
                    translated_lines[0] = drop_instructions(self.translate(source_lines[0], target_lang))
                translated = "\n".join(translated_lines)
        navigation = "**English** | [Հայերեն](README.hy.md) | [Русский](README.ru.md)"
        if navigation in source:
            translated = re.sub(r"^.*README\.hy\.md.*$", navigation, translated, count=1, flags=re.MULTILINE)
        return leading + translated + trailing

    def markdown(self, text: str, target_lang: str) -> str:
        if target_lang == "en":
            return text
        sections = re.split(r"(?m)(?=^#{1,6}\s)", text)
        output = [self.markdown_section(section, target_lang) for section in sections if section]
        self.save()
        return "".join(output)
