import argparse
import logging


def main() -> None:
    parser = argparse.ArgumentParser(prog="arm-cba-propmon")
    parser.add_argument("command", choices=("catalog", "fetch", "build", "translate", "docs", "snapshot", "qc"))
    parser.add_argument("--offline", action="store_true", help="only update the translation manifest; do not call LM Studio")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.command == "catalog":
        from .catalog import catalog
        catalog()
    elif args.command == "fetch":
        from .fetch import download_all
        download_all()
    elif args.command == "build":
        from .build import build
        build()
    elif args.command == "translate":
        from .translations import translate
        translate(offline=args.offline)
    elif args.command == "docs":
        from .docs import generate_docs
        generate_docs()
    elif args.command == "snapshot":
        from .snapshot import snapshot
        snapshot()
    elif args.command == "qc":
        from .build import print_qc
        print_qc()
