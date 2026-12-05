"""Command-line entry point for Athena's non-invasive foundation build."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from athena import __version__
from athena.preflight import default_data_root, run_preflight


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="athena", description="Athena game-harness foundation")
    root.add_argument("--version", action="version", version=f"Athena {__version__}")
    commands = root.add_subparsers(dest="command", required=True)
    preflight = commands.add_parser("preflight", help="run read-only safety and environment checks")
    preflight.add_argument("--data-root", type=Path, default=default_data_root())
    preflight.add_argument("--json", action="store_true")
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    checks = run_preflight(args.data_root)
    if args.json:
        print(json.dumps([check.__dict__ for check in checks], indent=2))
    else:
        for check in checks:
            print(f"{'PASS' if check.passed else 'WAIT'}  {check.name}: {check.detail}")
    # WAIT entries describe unimplemented/disabled runtime features, not a CLI failure.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
