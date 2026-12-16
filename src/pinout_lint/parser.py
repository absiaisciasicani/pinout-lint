"""Parse STM32CubeMX .ioc project files."""

import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class PinConfig:
    """Configuration of a single MCU pin."""

    pin: str
    signal: str = ""
    label: str = ""
    mode: str = ""
    pull: str = ""
    speed: str = ""
    locked: bool = False


@dataclass
class IocProject:
    """MCU metadata and configuration extracted from a CubeMX project."""

    mcu_name: str = ""
    mcu_family: str = ""
    package: str = ""
    pins: dict[str, PinConfig] = field(default_factory=dict)
    peripherals: list[str] = field(default_factory=list)
    raw_properties: dict[str, str] = field(default_factory=dict)


_PIN_INDEX = re.compile(r"Mcu\.Pin(\d+)")
_IP_INDEX = re.compile(r"Mcu\.IP(\d+)")
_PIN_PROPERTY = re.compile(
    r"(P[A-Z]\d+(?:[-_][^.]+)?)\."
    r"(?:Signal|GPIO_Label|Mode|GPIO_PuPd|GPIO_Speed|GPIO_SpeedFreq|Locked)"
)


def parse_ioc_text(text: str) -> IocProject:
    """Parse CubeMX project text, retaining unknown properties.

    Blank lines, comments, and malformed lines are ignored. Repeated keys
    use their last value. Indexed pins and peripherals follow numeric order.
    """
    properties: dict[str, str] = {}
    for line in text.lstrip("\ufeff").splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "!")):
            continue
        key, separator, value = line.partition("=")
        key = key.strip()
        if separator and key:
            properties[key] = value.strip()

    indexed_pins: dict[int, str] = {}
    indexed_ips: dict[int, str] = {}
    discovered_pins: dict[str, None] = {}

    for key, value in properties.items():
        match = _PIN_INDEX.fullmatch(key)
        if match:
            if value:
                indexed_pins[int(match.group(1))] = value
            continue

        match = _IP_INDEX.fullmatch(key)
        if match:
            if value:
                indexed_ips[int(match.group(1))] = value
            continue

        match = _PIN_PROPERTY.fullmatch(key)
        if match:
            discovered_pins[match.group(1)] = None

    pin_names = dict.fromkeys(indexed_pins[i] for i in sorted(indexed_pins))
    pin_names.update(discovered_pins)
    pins: dict[str, PinConfig] = {}
    for pin in pin_names:
        prefix = pin + "."
        pins[pin] = PinConfig(
            pin=pin,
            signal=properties.get(prefix + "Signal", ""),
            label=properties.get(prefix + "GPIO_Label", ""),
            mode=properties.get(prefix + "Mode", ""),
            pull=properties.get(prefix + "GPIO_PuPd", ""),
            speed=properties.get(
                prefix + "GPIO_Speed", properties.get(prefix + "GPIO_SpeedFreq", "")
            ),
            locked=properties.get(prefix + "Locked", "").lower() in ("true", "1", "yes"),
        )

    return IocProject(
        mcu_name=properties.get("Mcu.Name", ""),
        mcu_family=properties.get("Mcu.Family", ""),
        package=properties.get("Mcu.Package", ""),
        pins=pins,
        peripherals=[indexed_ips[i] for i in sorted(indexed_ips)],
        raw_properties=properties,
    )


def parse_ioc_file(path: 'str | Path') -> IocProject:
    """Read and parse a UTF-8 CubeMX project file, with or without a BOM."""
    return parse_ioc_text(Path(path).read_text(encoding="utf-8-sig"))
