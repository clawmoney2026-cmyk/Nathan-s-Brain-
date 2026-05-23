"""Unit conversion tool.

Construction work mixes feet/inches/yards/meters/CY/m3 every day. Centralise
the conversions so agents never have to do them inline.
"""

from __future__ import annotations

from nathan.agents.base import Tool

# Length conversions to meters
_LENGTH_TO_M: dict[str, float] = {
    "in": 0.0254,
    "inch": 0.0254,
    "inches": 0.0254,
    "ft": 0.3048,
    "feet": 0.3048,
    "foot": 0.3048,
    "yd": 0.9144,
    "yard": 0.9144,
    "yards": 0.9144,
    "m": 1.0,
    "meter": 1.0,
    "meters": 1.0,
    "cm": 0.01,
    "mm": 0.001,
}

# Volume conversions to cubic meters
_VOLUME_TO_M3: dict[str, float] = {
    "cf": 0.028316846592,
    "cubic_feet": 0.028316846592,
    "cy": 0.764554857984,
    "cubic_yards": 0.764554857984,
    "m3": 1.0,
    "cubic_meters": 1.0,
    "gallon": 0.003785411784,
    "gallons": 0.003785411784,
    "liter": 0.001,
    "liters": 0.001,
}

# Mass conversions to kg
_MASS_TO_KG: dict[str, float] = {
    "lb": 0.45359237,
    "lbs": 0.45359237,
    "pound": 0.45359237,
    "pounds": 0.45359237,
    "kg": 1.0,
    "kilogram": 1.0,
    "kilograms": 1.0,
    "ton": 907.18474,        # US short ton
    "tons": 907.18474,
    "tonne": 1000.0,         # metric ton
    "tonnes": 1000.0,
    "metric_ton": 1000.0,
}


def _convert(value: float, from_unit: str, to_unit: str, table: dict[str, float], kind: str) -> float:
    f = from_unit.lower().replace(" ", "_")
    t = to_unit.lower().replace(" ", "_")
    if f not in table:
        raise ValueError(f"Unknown {kind} unit {from_unit!r}. Known: {sorted(table)}")
    if t not in table:
        raise ValueError(f"Unknown {kind} unit {to_unit!r}. Known: {sorted(table)}")
    return float(value) * table[f] / table[t]


def unit_convert(value: float, from_unit: str, to_unit: str) -> dict:
    """Convert ``value`` from ``from_unit`` to ``to_unit``.

    Auto-detects whether the units are length / volume / mass.
    """
    f = from_unit.lower().replace(" ", "_")
    if f in _LENGTH_TO_M:
        result = _convert(value, from_unit, to_unit, _LENGTH_TO_M, "length")
        kind = "length"
    elif f in _VOLUME_TO_M3:
        result = _convert(value, from_unit, to_unit, _VOLUME_TO_M3, "volume")
        kind = "volume"
    elif f in _MASS_TO_KG:
        result = _convert(value, from_unit, to_unit, _MASS_TO_KG, "mass")
        kind = "mass"
    else:
        raise ValueError(
            f"Unknown unit {from_unit!r}. Supported families: length, volume, mass."
        )
    return {
        "value": value,
        "from_unit": from_unit,
        "to_unit": to_unit,
        "kind": kind,
        "result": round(result, 6),
    }


UNIT_CONVERT_TOOL = Tool(
    name="unit_convert",
    description=(
        "Convert a value between units. Supports length (in, ft, yd, m, cm, mm), "
        "volume (cf, cy, m3, gallons, liters), and mass (lb, kg, ton, tonne). "
        "Use this whenever Nathan is reading off plans in one unit and needs "
        "the answer in another."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "value": {"type": "number"},
            "from_unit": {"type": "string"},
            "to_unit": {"type": "string"},
        },
        "required": ["value", "from_unit", "to_unit"],
    },
    func=unit_convert,
)
