"""Audit STM32CubeMX pin configurations and compare project revisions."""

import re
from dataclasses import dataclass, fields

from .parser import IocProject, PinConfig


@dataclass
class LintIssue:
    """A single finding for an MCU pin."""

    rule_id: str
    severity: str
    pin: str
    message: str


_DEBUG_SIGNALS = {
    "PA13": "SYS_JTMS-SWDIO",
    "PA14": "SYS_JTCK-SWCLK",
}
_PHYSICAL_PIN = re.compile(r"(P[A-Z]\d+)(?:[-_].+)?")
_I2C_SIGNAL = re.compile(r"I2C\d*_", re.IGNORECASE)


def lint_project(project: IocProject) -> list[LintIssue]:
    """Return pinout findings in project pin order.

    Duplicate labels are reported on every affected pin. Pins without a
    signal are inactive, and virtual CubeMX pins are excluded from audits.
    """
    issues: list[LintIssue] = []
    labels: dict[str, list[str]] = {}

    for pin, config in project.pins.items():
        label = config.label.strip()
        if label and _PHYSICAL_PIN.fullmatch(pin):
            labels.setdefault(label, []).append(pin)

    for pin, config in project.pins.items():
        match = _PHYSICAL_PIN.fullmatch(pin)
        if not match:
            continue

        label = config.label.strip()
        signal = config.signal.strip()
        if label and len(labels[label]) > 1:
            others = ", ".join(name for name in labels[label] if name != pin)
            issues.append(
                LintIssue(
                    "duplicate-label",
                    "error",
                    pin,
                    f"GPIO label '{label}' is also used by {others}.",
                )
            )

        if not signal:
            continue

        expected = _DEBUG_SIGNALS.get(match.group(1))
        if expected and signal != expected:
            issues.append(
                LintIssue(
                    "debug-pin-repurposed",
                    "warning",
                    pin,
                    f"Debug pin {pin} is assigned to {signal} instead of {expected}.",
                )
            )

        if signal.startswith("GPIO_") and not label:
            issues.append(
                LintIssue(
                    "unlabeled-gpio",
                    "info",
                    pin,
                    f"GPIO pin {pin} has no custom label.",
                )
            )

        if not config.locked:
            issues.append(
                LintIssue(
                    "unlocked-pin",
                    "info",
                    pin,
                    f"Active pin {pin} ({signal}) is unlocked.",
                )
            )

        if _I2C_SIGNAL.match(signal) and config.pull.strip().upper() in (
            "NOPULL",
            "GPIO_NOPULL",
        ):
            issues.append(
                LintIssue(
                    "i2c-no-pullup",
                    "warning",
                    pin,
                    f"{signal} has no internal pull-up. Verify external pull-ups.",
                )
            )

    return issues


def diff_projects(old: IocProject, new: IocProject) -> dict:
    """Compare parsed pin configurations and peripheral membership.

    Added and removed entries are sorted lists of names. Changed pins map
    each pin name to its modified fields, each with an old and new value.
    """
    old_pins = set(old.pins)
    new_pins = set(new.pins)
    old_peripherals = set(old.peripherals)
    new_peripherals = set(new.peripherals)
    changed_pins: dict[str, dict] = {}

    for pin in sorted(old_pins & new_pins):
        before = old.pins[pin]
        after = new.pins[pin]
        changes = {}
        for field in fields(PinConfig):
            if field.name == "pin":
                continue
            old_value = getattr(before, field.name)
            new_value = getattr(after, field.name)
            if old_value != new_value:
                changes[field.name] = {"old": old_value, "new": new_value}
        if changes:
            changed_pins[pin] = changes

    return {
        "added_pins": sorted(new_pins - old_pins),
        "removed_pins": sorted(old_pins - new_pins),
        "changed_pins": changed_pins,
        "added_peripherals": sorted(new_peripherals - old_peripherals),
        "removed_peripherals": sorted(old_peripherals - new_peripherals),
    }
