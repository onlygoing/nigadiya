"""Command line interface: python -m app.cli --criteria ... --package ..."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .export import to_json, to_markdown
from .service import run_check


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Preliminary procurement pre-check")
    parser.add_argument("--criteria", required=True, help="Path to criteria JSON")
    parser.add_argument("--package", required=True, help="Directory with the document package")
    parser.add_argument("--json", dest="json_path", help="Write JSON report to this path")
    parser.add_argument("--markdown", dest="md_path", help="Write Markdown report to this path")
    args = parser.parse_args(argv)

    report = run_check(Path(args.criteria), Path(args.package))
    if args.json_path:
        Path(args.json_path).write_text(to_json(report), encoding="utf-8")
    if args.md_path:
        Path(args.md_path).write_text(to_markdown(report), encoding="utf-8")
    if not args.json_path and not args.md_path:
        sys.stdout.write(to_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
