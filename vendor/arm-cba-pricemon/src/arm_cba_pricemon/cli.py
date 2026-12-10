import argparse
import logging
import subprocess
import sys

from . import config


def main() -> None:
    parser = argparse.ArgumentParser(prog="arm-cba-pricemon")
    parser.add_argument("command", choices=("collect", "build", "translate", "docs", "notebook", "snapshot", "qc", "all"))
    parser.add_argument("--offline", action="store_true", help="Refresh the translation manifest without calling LM Studio")
    parser.add_argument("--force", action="store_true", help="Download source files again even when checksums match")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")

    if args.command == "collect":
        from .collect import collect
        collect(force=args.force)
    elif args.command == "build":
        from .build import build
        build()
    elif args.command == "translate":
        from .translations import translate
        translate(offline=args.offline)
    elif args.command == "docs":
        from .docs import generate
        generate()
    elif args.command == "notebook":
        subprocess.run([sys.executable, str(config.ROOT / "scripts" / "run_notebook.py")], check=True)
    elif args.command == "snapshot":
        from .snapshot import create_snapshot
        create_snapshot()
    elif args.command == "qc":
        from .build import print_qc
        print_qc()
    elif args.command == "all":
        from .build import build
        from .collect import collect
        from .docs import generate
        from .snapshot import create_snapshot
        from .translations import translate
        collect(force=args.force)
        build()
        translate(offline=args.offline)
        build()
        generate()
        subprocess.run([sys.executable, str(config.ROOT / "scripts" / "run_notebook.py")], check=True)
        create_snapshot()
