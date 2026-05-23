"""Excavation math — cut/fill, swell, equipment hours.

Each function is wrapped in a `Tool` so the agents can invoke it. The schemas
are kept close to the function so they don't drift apart.
"""

from __future__ import annotations

from nathan.agents.base import Tool
from nathan.knowledge.excavation import equipment_productivity, soil_swell

# ── Units ───────────────────────────────────────────────────────────────────
# Internally we work in feet and cubic yards. 27 cubic feet = 1 cubic yard.

CUBIC_FEET_PER_YARD = 27.0


# ── Functions ───────────────────────────────────────────────────────────────


def calc_cut_fill_volume(
    length_ft: float,
    width_ft: float,
    avg_depth_ft: float,
) -> dict:
    """Bank volume of a rectangular cut or fill.

    Returns both cubic feet and cubic yards for clarity.
    """
    cf = float(length_ft) * float(width_ft) * float(avg_depth_ft)
    cy = cf / CUBIC_FEET_PER_YARD
    return {
        "length_ft": length_ft,
        "width_ft": width_ft,
        "avg_depth_ft": avg_depth_ft,
        "volume_cubic_feet": round(cf, 2),
        "volume_bank_cubic_yards": round(cy, 2),
        "note": (
            "Bank cubic yards (BCY) = in-ground volume. For haul-off truck counts, "
            "multiply by the soil swell factor — use apply_soil_swell."
        ),
    }


def apply_soil_swell(
    bank_cubic_yards: float,
    soil_type: str,
) -> dict:
    """Convert bank yards (in-ground) to loose yards (in the truck)."""
    factor = soil_swell(soil_type)
    loose = float(bank_cubic_yards) * factor
    return {
        "bank_cubic_yards": bank_cubic_yards,
        "soil_type": soil_type,
        "swell_factor": factor,
        "loose_cubic_yards": round(loose, 2),
        "approx_extra_pct": round((factor - 1.0) * 100, 1),
    }


def estimate_equipment_hours(
    bank_cubic_yards: float,
    machine: str,
    size: str,
    soil_type: str,
    efficiency_pct: float = 80.0,
) -> dict:
    """Estimate machine hours to move a given bank volume.

    ``efficiency_pct`` knocks rated productivity down for real-world conditions
    (operator fatigue, tight access, weather). 80% is a reasonable default.
    """
    rated = equipment_productivity(machine, size, soil_type)
    effective = rated * (float(efficiency_pct) / 100.0)
    hours = float(bank_cubic_yards) / effective if effective > 0 else float("inf")
    return {
        "machine": machine,
        "size": size,
        "soil_type": soil_type,
        "bank_cubic_yards": bank_cubic_yards,
        "rated_bcy_per_hour": rated,
        "efficiency_pct": efficiency_pct,
        "effective_bcy_per_hour": round(effective, 1),
        "estimated_hours": round(hours, 2),
        "note": (
            "Hours are sustained-production hours, not on-site hours. "
            "Add setup, mobilization, and breaks separately."
        ),
    }


def estimate_truck_loads(
    loose_cubic_yards: float,
    truck_capacity_cy: float = 14.0,
) -> dict:
    """Round up loose yards to whole truck loads (default: tri-axle dump ~14 CY)."""
    import math

    capacity = float(truck_capacity_cy)
    loose = float(loose_cubic_yards)
    loads = math.ceil(loose / capacity) if capacity > 0 else 0
    return {
        "loose_cubic_yards": loose,
        "truck_capacity_cy": capacity,
        "truck_loads": loads,
        "last_load_partial_pct": (
            round(100 * (loose - (loads - 1) * capacity) / capacity, 1)
            if loads > 0
            else 0
        ),
    }


# ── Anthropic tool schemas ──────────────────────────────────────────────────

CUT_FILL_TOOL = Tool(
    name="calc_cut_fill_volume",
    description=(
        "Calculate bank volume (in cubic feet and cubic yards) for a rectangular "
        "cut or fill area. Use this before any haul-off, fill, or grading estimate. "
        "Input dimensions are in feet."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "length_ft": {"type": "number", "description": "Length of the area in feet."},
            "width_ft": {"type": "number", "description": "Width of the area in feet."},
            "avg_depth_ft": {
                "type": "number",
                "description": "Average cut or fill depth in feet (positive number).",
            },
        },
        "required": ["length_ft", "width_ft", "avg_depth_ft"],
    },
    func=calc_cut_fill_volume,
)

SWELL_TOOL = Tool(
    name="apply_soil_swell",
    description=(
        "Convert bank cubic yards (in-ground volume) to loose cubic yards "
        "(volume in the truck after excavation). Required for truck count and "
        "haul-off estimates. Use the soil_type closest to site conditions."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "bank_cubic_yards": {
                "type": "number",
                "description": "In-ground (bank) volume in cubic yards.",
            },
            "soil_type": {
                "type": "string",
                "enum": [
                    "sand",
                    "gravel",
                    "common_earth",
                    "clay_dry",
                    "clay_wet",
                    "topsoil",
                    "rock_blasted",
                    "rock_ripped",
                ],
                "description": (
                    "Soil classification. 'common_earth' is the typical mix on most "
                    "residential / light commercial sites."
                ),
            },
        },
        "required": ["bank_cubic_yards", "soil_type"],
    },
    func=apply_soil_swell,
)

EQUIPMENT_HOURS_TOOL = Tool(
    name="estimate_equipment_hours",
    description=(
        "Estimate how many production hours a specific machine will need to move "
        "a given bank volume. Rated productivity is multiplied by efficiency_pct "
        "(default 80%) to reflect real-world site conditions."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "bank_cubic_yards": {"type": "number"},
            "machine": {
                "type": "string",
                "enum": ["excavator", "dozer", "skid_steer"],
            },
            "size": {
                "type": "string",
                "description": (
                    "Size class. For excavator: '0.5_cy' | '1.0_cy' | '2.0_cy'. "
                    "For dozer: 'small_d4' | 'medium_d6'. For skid_steer: 'compact'."
                ),
            },
            "soil_type": {
                "type": "string",
                "enum": [
                    "sand",
                    "gravel",
                    "common_earth",
                    "clay_dry",
                    "clay_wet",
                    "topsoil",
                    "rock_blasted",
                    "rock_ripped",
                ],
            },
            "efficiency_pct": {
                "type": "number",
                "description": "0-100. Default 80. Drop to ~60 for tight access or wet weather.",
            },
        },
        "required": ["bank_cubic_yards", "machine", "size", "soil_type"],
    },
    func=estimate_equipment_hours,
)

TRUCK_LOADS_TOOL = Tool(
    name="estimate_truck_loads",
    description=(
        "Round loose cubic yards up to whole truck loads. Default capacity is "
        "14 CY (typical tri-axle dump). Override truck_capacity_cy if needed."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "loose_cubic_yards": {"type": "number"},
            "truck_capacity_cy": {
                "type": "number",
                "description": "Truck capacity in cubic yards. Default 14.",
            },
        },
        "required": ["loose_cubic_yards"],
    },
    func=estimate_truck_loads,
)


EXCAVATION_TOOLS = [
    CUT_FILL_TOOL,
    SWELL_TOOL,
    EQUIPMENT_HOURS_TOOL,
    TRUCK_LOADS_TOOL,
]
