"""Clean-up of local machine translations and the reviewed translation memory."""

import csv
from pathlib import Path

from arm_cba_stats.prose import drop_instructions
from arm_cba_stats.translations import sanitize_translation

TRANSLATIONS = Path(__file__).resolve().parents[1] / "data" / "translations"


def test_russian_labels_lose_the_drachma_and_the_trailing_period():
    assert sanitize_translation("Кредиты, миллионы драхм.", "ru") == "Кредиты, миллионы драм"
    assert sanitize_translation("Первое предложение. Второе предложение.", "ru") == "Первое предложение. Второе предложение."


def test_translation_headings_and_instruction_paragraphs_are_removed():
    assert sanitize_translation("**Russian Translation:** Денежная база", "ru") == "Денежная база"
    leaked = "You are a professional translator. Produce only the translation.\n\nMonetary base"
    assert sanitize_translation(leaked, "en") == "Monetary base"


def test_documentation_drops_instruction_paragraphs_in_three_languages():
    text = ("## Կարևոր վերապահումներ\n\nԱռաջին պարբերություն։\n\n"
            "Մասնագիտական անգլերենից հայերեն թարգմանիչ եք։ Ձեր նպատակը...\n\n"
            "Вы профессиональный переводчик.\n\nՎերջին պարբերություն։")
    assert drop_instructions(text) == "## Կարևոր վերապահումներ\n\nԱռաջին պարբերություն։\n\nՎերջին պարբերություն։"


def test_reviewed_overrides_are_unique_complete_and_free_of_model_output():
    with (TRANSLATIONS / "overrides.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    keys = [row["hy"] for row in rows]
    assert len(keys) == len(set(keys)), "an Armenian text has two reviewed translations"
    for row in rows:
        assert row["en"].strip() and row["ru"].strip(), row["hy"]
        assert "драхм" not in row["ru"] and "translate" not in row["ru"].casefold(), row["hy"]
        assert not any("Ա" <= letter <= "և" for letter in row["ru"]), row["hy"]
