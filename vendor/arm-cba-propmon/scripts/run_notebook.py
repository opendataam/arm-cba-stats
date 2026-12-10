from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]

for lang in ("en", "hy", "ru"):
    path = ROOT / "docs" / lang / "examples.ipynb"
    notebook = nbformat.read(path, as_version=4)
    client = NotebookClient(notebook, timeout=240, kernel_name="python3", resources={"metadata": {"path": str(ROOT)}})
    client.execute()
    nbformat.write(notebook, path)
    print(f"Executed {path.relative_to(ROOT)}: {sum(cell.cell_type == 'code' for cell in notebook.cells)} code cells")
