# Translation pipeline

## Local model

All significant Armenian source strings are translated by **`translategemma-12b-it`** running locally in LM Studio. The client calls `http://127.0.0.1:1234/v1/chat/completions`; no external translation API is used.

```bash
lms server start
lms load translategemma-12b-it
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon translate
```

The current memory contains 27 source texts and 54 target strings: 18 indicators, four comparison labels, page title, period label, indicator column header, source attribution and unit label, each in English and Russian.

## Prompt and terminology

The prompt version is `professional_price_stats_v2`. It uses the full professional TranslateGemma instruction with explicit `hy`, `en` and `ru` codes. The official English CBA label is supplied only as terminology context. Conditional notes disambiguate `աճողական` (cumulative, not growth) and `ոգ. խմիչք` (alcoholic beverages, not soft drinks).

Official English context resolves domain terms such as core inflation and Communication. The pipeline does not silently substitute the official English text for model output: TranslationGemma's response is stored separately in `translation.en` and `translation.ru`.

The client strips only an exact echoed instruction prefix, then rejects corrupted text, remaining instruction leakage, retained Armenian in targets and Russian output without Cyrillic. Temperature is zero. Model/runtime updates can still change output, so the persistent CSV is the reproducibility boundary.

## Official versus model labels

- `translation.en` — TranslationGemma English alternative;
- `translation.ru` — TranslationGemma Russian translation;
- `translation.en_official` — English text published by CBA where available;
- `dim_indicator.label_en`, `dim_comparison.label_en`, `source_note.note_en` — official English preferred for analysis;
- corresponding `label_ru`/`note_ru` fields — TranslationGemma Russian;
- Armenian fields retain the cleaned source text.

`model`, `method`, `prompt_version` and `reviewed` make translation provenance queryable. `reviewed` remains false unless explicitly changed by a human reviewer.

## Persistent memory

`data/translations/labels.csv` is keyed by deterministic `text_id` and includes text type/key, Armenian source, both targets, official English, method, model, prompt version and review status. Running `translate` requests only missing outputs. A changed Armenian source or prompt version invalidates old targets for that text.

To refresh the manifest without calling LM Studio:

```bash
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon translate --offline
```

After translation, rerun `build`. Later builds use only the CSV and can run offline.

## Curated overrides

`data/translations/overrides.csv` has columns `text_id,en,ru,reviewed`. Non-empty values for an existing text ID take precedence and set `method = manual_override`. This is the appropriate place for expert terminology corrections; do not edit generated analytical tables by hand. The original model output should be retained in version history if an override is introduced.

## Troubleshooting

- **Connection refused:** run `lms server start` and verify `curl http://127.0.0.1:1234/v1/models`.
- **Model missing:** install/load `translategemma-12b-it`; the client refuses to substitute another model.
- **Output validation error:** inspect the reported source text and response, adjust the versioned prompt or add a curated override, then rerun. Successful cached strings are preserved after each checkpoint.
- **Different output after model/runtime update:** expected unless the existing `labels.csv` is retained. Commit the memory with the data snapshot for reproducible builds.
