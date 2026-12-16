"""Clean-up of local machine translations and the reviewed translation memory."""

import csv
from pathlib import Path

from arm_cba_stats.prose import drop_instructions
from arm_cba_stats.translations import invalid_translation, sanitize_translation

TRANSLATIONS = Path(__file__).resolve().parents[1] / "data" / "translations"


def test_russian_labels_lose_the_drachma_and_the_trailing_period():
    assert sanitize_translation("Кредиты, миллионы драхм.", "ru") == "Кредиты, миллионы драм"
    assert sanitize_translation("Первое предложение. Второе предложение.", "ru") == "Первое предложение. Второе предложение."


def test_translation_headings_and_instruction_paragraphs_are_removed():
    assert sanitize_translation("**Russian Translation:** Денежная база", "ru") == "Денежная база"
    leaked = "You are a professional translator. Produce only the translation.\n\nMonetary base"
    assert sanitize_translation(leaked, "en") == "Monetary base"


def test_echoed_prompts_are_removed_from_label_translations():
    echoed = ("Translate the following text from Armenian (hy) into Russian (ru). Translate every word and abbreviation, "
              "but preserve all numbers and numeric formatting. Return only the Russian translation. Do not repeat the "
              "prompt or source text and do not add comments. [1] Смотрите: https://www.cba.am/x.pdf и")
    assert sanitize_translation(echoed, "ru") == "[1] Смотрите: https://www.cba.am/x.pdf и"
    invented = ("You are a professional Armenian translator tasked with converting text from Armenian to English. "
                "Please provide only the English translation. Here's the Armenian text you need to translate: "
                "\"Let's say that for country 'j' (Armenia), we need to determine an effective exchange rate.\"")
    assert sanitize_translation(invented, "en") == ("Let's say that for country 'j' (Armenia), we need to determine an "
                                                    "effective exchange rate.")
    assert invalid_translation("Translate the following text from Armenian (hy) into English (en).", "en")


def test_label_memory_holds_no_model_instructions():
    with (TRANSLATIONS / "labels.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            for lang in ("en", "ru"):
                lower = (row[lang] or "").casefold()
                assert "translate the following" not in lower and "you are a professional" not in lower, row["hy"]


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
