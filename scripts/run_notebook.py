from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]

for lang in ("en", "hy", "ru"):
    path = ROOT / "docs" / lang / "examples.ipynb"
    notebook = nbformat.read(path, as_version=4)
    client = NotebookClient(notebook, timeout=300, kernel_name="python3", resources={"metadata": {"path": str(ROOT)}})
    client.execute()
    path.write_bytes(nbformat.writes(notebook).encode("utf-8"))
    charts = sum(
        output.get("output_type") == "display_data" and "image/png" in output.get("data", {})
        for cell in notebook.cells if cell.cell_type == "code" for output in cell.get("outputs", [])
    )
    print(f"Executed {path.relative_to(ROOT)}: {sum(cell.cell_type == 'code' for cell in notebook.cells)} code cells, {charts} charts")
