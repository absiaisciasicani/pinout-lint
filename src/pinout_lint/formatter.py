"""Export STM32CubeMX pinouts, lint findings, and project differences."""

import csv
import html
import io
from collections.abc import Iterable

from .linter import LintIssue
from .parser import IocProject


_PIN_HEADERS = ("Pin", "Signal", "Label", "Mode", "Pull", "Locked")


def _markdown(value: object) -> str:
    """Escape a value for use in GitHub Markdown tables and text."""
    if value is None:
        return ""
    text = html.escape(str(value), quote=False)
    for character in ("\\", "|", "`", "*", "_", "[", "]", "~"):
        text = text.replace(character, "\\" + character)
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br>")


def _table(headers: tuple[str, ...], rows: Iterable[Iterable[object]]) -> str:
    """Build a Markdown table with consistently escaped cells."""
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_markdown(value) for value in row) + " |")
    return "\n".join(lines)


def _pin_rows(project: IocProject) -> Iterable[tuple[str, ...]]:
    """Yield pin documentation in the order retained by the parser."""
    for pin, config in project.pins.items():
        yield (
            pin,
            config.signal,
            config.label,
            config.mode,
            config.pull,
            "Yes" if config.locked else "No",
        )


def render_pinout_markdown(project: IocProject) -> str:
    """Render MCU metadata and a GitHub-compatible pinout table."""
    lines = [
        "# MCU Pinout",
        "",
        f"- **MCU:** {_markdown(project.mcu_name or 'Unknown')}",
        f"- **Family:** {_markdown(project.mcu_family or 'Unknown')}",
        f"- **Package:** {_markdown(project.package or 'Unknown')}",
        f"- **Pins:** {len(project.pins)}",
        "",
        _table(_PIN_HEADERS, _pin_rows(project)),
    ]
    return "\n".join(lines) + "\n"


def render_pinout_csv(project: IocProject) -> str:
    """Render the pinout as CSV with a header and standard CSV quoting."""
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(_PIN_HEADERS)
    writer.writerows(_pin_rows(project))
    return output.getvalue()


def render_lint_markdown(issues: list[LintIssue]) -> str:
    """Render lint findings in their original reporting order."""
    lines = ["# Pinout Lint Report", ""]
    if not issues:
        lines.append("No issues found.")
    else:
        counts: dict[str, int] = {}
        for issue in issues:
            counts[issue.severity] = counts.get(issue.severity, 0) + 1

        summary = ", ".join(
            f"{_markdown(severity)}: {count}"
            for severity, count in sorted(counts.items())
        )
        lines.extend([
            f"**Total issues:** {len(issues)} ({summary})",
            "",
            _table(
                ("Severity", "Rule", "Pin", "Message"),
                (
                    (issue.severity, issue.rule_id, issue.pin, issue.message)
                    for issue in issues
                ),
            ),
        ])
    return "\n".join(lines) + "\n"


def _diff_section(diff: dict, category: str, change: str):
    """Read a change group from a flat or category-grouped diff."""
    for key in (f"{change}_{category}", f"{category}_{change}"):
        if key in diff:
            return diff[key]
    return diff.get(category, {}).get(change, {})


def _diff_value(value: object) -> object:
    """Make cleared fields and boolean changes explicit in reviews."""
    if value is None or value == "":
        return "(empty)"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return value


def render_diff_markdown(diff: dict) -> str:
    """Render pin and peripheral changes for a GitHub pull request."""
    lines = ["# Pinout Diff", ""]
    added_pins = _diff_section(diff, "pins", "added")
    removed_pins = _diff_section(diff, "pins", "removed")
    changed_pins = _diff_section(diff, "pins", "changed")
    added_peripherals = _diff_section(diff, "peripherals", "added")
    removed_peripherals = _diff_section(diff, "peripherals", "removed")

    if not any((
        added_pins,
        removed_pins,
        changed_pins,
        added_peripherals,
        removed_peripherals,
    )):
        return "# Pinout Diff\n\nNo changes detected.\n"

    lines.append(
        f"**Pins:** {len(added_pins)} added, {len(removed_pins)} removed, "
        f"{len(changed_pins)} changed."
    )
    lines.append(
        f"\n**Peripherals:** {len(added_peripherals)} added, "
        f"{len(removed_peripherals)} removed."
    )

    for heading, names in (
        ("Added Pins", added_pins),
        ("Removed Pins", removed_pins),
    ):
        if names:
            lines.extend(["", f"## {heading}", ""])
            lines.extend(f"- {_markdown(name)}" for name in sorted(names))

    if changed_pins:
        rows = []
        for pin in sorted(changed_pins):
            for field, values in changed_pins[pin].items():
                if isinstance(values, dict):
                    old = values.get("old", values.get("before"))
                    new = values.get("new", values.get("after"))
                else:
                    old, new = values
                rows.append((pin, field, _diff_value(old), _diff_value(new)))
        lines.extend([
            "",
            "## Changed Pins",
            "",
            _table(("Pin", "Field", "Old", "New"), rows),
        ])

    for heading, names in (
        ("Added Peripherals", added_peripherals),
        ("Removed Peripherals", removed_peripherals),
    ):
        if names:
            lines.extend(["", f"## {heading}", ""])
            lines.extend(f"- {_markdown(name)}" for name in sorted(names))

    return "\n".join(lines) + "\n"
