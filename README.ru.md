# Статистика Центрального банка Армении в DuckDB

[English](README.md) | [Հայերեն](README.hy.md) | **Русский**

Воспроизводимый сборщик и трёхъязычная база DuckDB для [портала статистики ЦБ Армении](https://www.cba.am/en/statistics). Проект интегрирует готовые данные `arm-cba-pricemon` и `arm-cba-propmon` и использует подход к происхождению данных из `arm-tax-stats`.

## Сборка

```bash
make install
lms server start
lms load translategemma-12b-it --ttl 7200
make all
```

Требуется Python 3.10+. Перевод выполняется только локальной моделью `translategemma-12b-it` через LM Studio. Для автономной пересборки из сохранённых источников: `make integrate build docs notebook snapshot`.

Документация и исполняемые Jupyter Notebook находятся в `docs/en/`, `docs/hy/` и `docs/ru/`. Права на исходные данные принадлежат Центральному банку Армении и исходным издателям. Лицензия на код репозитория не выбрана.
