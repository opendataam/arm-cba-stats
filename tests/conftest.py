"""Shared helpers: synthetic worksheet grids and the built database, when present."""

from pathlib import Path

import duckdb
import pytest

from arm_cba_stats.workbook_series import Grid

DATABASE = Path(__file__).resolve().parents[1] / "data" / "arm_cba_stats.duckdb"


def make_grid(rows: list[list]) -> Grid:
    """Grid from rows of cells (row 1 first, column A first): str is text, int/float is a number, None is empty."""
    cells = []
    for row_number, row in enumerate(rows, 1):
        for col_number, value in enumerate(row, 1):
            if value is None:
                continue
            if isinstance(value, str):
                cells.append((row_number, col_number, "s", value, None))
            else:
                cells.append((row_number, col_number, "n", None, float(value)))
    return Grid(cells)


@pytest.fixture
def grid():
    return make_grid


@pytest.fixture(scope="session")
def db():
    if not DATABASE.exists():
        pytest.skip("data/arm_cba_stats.duckdb is not built")
    connection = duckdb.connect(str(DATABASE), read_only=True)
    yield connection
    connection.close()
