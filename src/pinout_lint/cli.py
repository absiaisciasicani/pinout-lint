"""Command-line interface for pinout-lint."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Optional, Sequence

from .formatter import (
    render_diff_markdown,
    render_lint_markdown,
    render_pinout_csv,
    render_pinout_markdown,
)
from .linter import diff_projects, lint_project
from .parser import parse_ioc_file


def _build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="pinout-lint",
        description="Audit, export, and compare STM32CubeMX pinouts.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    lint = commands.add_parser("lint", help="Audit a CubeMX pinout.")
    lint.add_argument("file", type=Path, metavar="FILE.ioc")
    lint.add_argument(
        "--strict", action="store_true", help="Treat warnings as failures."
    )
    lint.add_argument("--json", action="store_true", help="Emit JSON.")

    export = commands.add_parser("export", help="Export a CubeMX pinout.")
    export.add_argument("file", type=Path, metavar="FILE.ioc")
    export.add_argument(
        "--format",
        choices=("md", "csv", "json"),
        default="md",
        help="Output format (default: md).",
    )
    export.add_argument(
        "--output", type=Path, metavar="FILE", help="Write output to a file."
    )

    diff = commands.add_parser("diff", help="Compare two CubeMX projects.")
    diff.add_argument("old", type=Path, metavar="OLD.ioc")
    diff.add_argument("new", type=Path, metavar="NEW.ioc")
    diff.add_argument("--json", action="store_true", help="Emit JSON.")
    diff.add_argument(
        "--output", type=Path, metavar="FILE", help="Write output to a file."
    )

    return parser


def _render_json(value: object) -> str:
    """Serialize a report as readable JSON."""
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _write_output(content: str, output: Optional[Path]) -> None:
    """Write a report to stdout or a UTF-8 file, preserving CSV line endings."""
    if output is None:
        sys.stdout.write(content)
    else:
        with output.open("w", encoding="utf-8", newline="") as stream:
            stream.write(content)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run pinout-lint and return its process exit status."""
    args = _build_parser().parse_args(argv)

    try:
        if args.command == "lint":
            issues = lint_project(parse_ioc_file(args.file))
            if args.json:
                content = _render_json([asdict(issue) for issue in issues])
            else:
                content = render_lint_markdown(issues)
            _write_output(content, None)
            return int(any(
                issue.severity == "error"
                or (args.strict and issue.severity == "warning")
                for issue in issues
            ))

        if args.command == "export":
            project = parse_ioc_file(args.file)
            if args.format == "json":
                content = _render_json(asdict(project))
            elif args.format == "csv":
                content = render_pinout_csv(project)
            else:
                content = render_pinout_markdown(project)
        else:
            old = parse_ioc_file(args.old)
            new = parse_ioc_file(args.new)
            changes = diff_projects(old, new)
            if args.json:
                content = _render_json(changes)
            else:
                content = render_diff_markdown(changes)

        _write_output(content, args.output)
        return 0
    except (OSError, ValueError) as exc:
        print(f"pinout-lint: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
