import argparse
import logging


def main() -> None:
    parser = argparse.ArgumentParser(prog="arm-cba-stats")
    parser.add_argument("command", choices=("catalog", "fetch", "integrate", "build", "translate", "docs", "snapshot", "release", "qc"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--tag", help="release tag (default: data- and the catalogue date)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.command == "catalog":
        from .catalog import catalog
        catalog(refresh=args.refresh)
    elif args.command == "fetch":
        from .fetch import fetch
        fetch()
    elif args.command == "integrate":
        from .integrate import integrate
        integrate()
    elif args.command == "build":
        from .build import build
        build()
    elif args.command == "translate":
        from .translations import translate
        translate(offline=args.offline, workers=args.workers)
    elif args.command == "docs":
        from .docs import generate
        generate()
    elif args.command == "snapshot":
        from .snapshot import snapshot
        snapshot()
    elif args.command == "release":
        from .release import release
        release(tag=args.tag)
    elif args.command == "qc":
        from .build import print_qc
        print_qc()


if __name__ == "__main__":
    main()
