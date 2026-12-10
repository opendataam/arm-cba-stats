# ruff: noqa: F821
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
c.ServerApp.root_dir = str(ROOT)
c.ServerApp.open_browser = True
c.ServerApp.token = ""
c.ServerApp.password = ""
