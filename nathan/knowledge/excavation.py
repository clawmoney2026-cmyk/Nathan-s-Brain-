"""Excavation domain constants.

Numbers are industry-typical starting points for North American work.
Replace with Nathan's measured rates as we gather them.

Sources for the defaults:
  - Caterpillar Performance Handbook (general productivity ranges)
  - "Estimating Excavation" by Deryl Burch (soil swell tables)

Volumes are in **bank cubic yards (BCY)** unless noted otherwise. Soil moves
through three states: bank (in-ground), loose (after excavation), compacted
(after placement). Swell factor = loose volume / bank volume.
"""

from __future__ import annotations

# ── Soil classification ─────────────────────────────────────────────────────
# Names chosen to match how most U.S. contractors talk about it.

SOIL_TYPES: tuple[str, ...] = (
    "sand",
    "gravel",
    "common_earth",   # mix of clay, silt, sand — the typical site dirt
    "clay_dry",
    "clay_wet",
    "topsoil",
    "rock_blasted",   # blasted/shot rock
    "rock_ripped",    # ripper-loosened rock
)


# ── Soil swell factors ──────────────────────────────────────────────────────
# loose_volume = bank_volume * (1 + swell%)
# Numbers are mid-range typicals; field conditions vary.

SOIL_SWELL_FACTORS: dict[str, float] = {
    "sand": 1.12,           # ~12% swell
    "gravel": 1.12,
    "common_earth": 1.25,   # ~25% — most common case on residential sites
    "clay_dry": 1.30,
    "clay_wet": 1.40,
    "topsoil": 1.25,
    "rock_blasted": 1.65,   # ~65% — big number, easy to underestimate
    "rock_ripped": 1.50,
}


def soil_swell(soil_type: str) -> float:
    """Return the swell factor for a soil type. Raises on unknown type."""
    key = soil_type.lower().replace(" ", "_")
    if key not in SOIL_SWELL_FACTORS:
        raise ValueError(
            f"Unknown soil type {soil_type!r}. Known: {', '.join(SOIL_TYPES)}"
        )
    return SOIL_SWELL_FACTORS[key]


# ── Equipment productivity ──────────────────────────────────────────────────
# Bucket size in cubic yards mapped to nominal BCY/hour by soil type.
# These are sustained rates assuming a competent operator, 50-minute hour,
# good loading conditions. Cut by 20–30% for tight sites or rough terrain.

EQUIPMENT_PRODUCTIVITY: dict[str, dict[str, dict[str, float]]] = {
    # Crawler excavators by bucket size
    "excavator": {
        "0.5_cy": {  # ~5–8 ton class, e.g. CAT 305
            "sand": 35,
            "gravel": 30,
            "common_earth": 30,
            "clay_dry": 25,
            "clay_wet": 20,
            "topsoil": 35,
            "rock_blasted": 15,
            "rock_ripped": 10,
        },
        "1.0_cy": {  # ~20 ton class, e.g. CAT 320
            "sand": 75,
            "gravel": 65,
            "common_earth": 60,
            "clay_dry": 55,
            "clay_wet": 45,
            "topsoil": 75,
            "rock_blasted": 35,
            "rock_ripped": 25,
        },
        "2.0_cy": {  # ~35 ton class, e.g. CAT 336
            "sand": 150,
            "gravel": 135,
            "common_earth": 125,
            "clay_dry": 115,
            "clay_wet": 95,
            "topsoil": 150,
            "rock_blasted": 75,
            "rock_ripped": 55,
        },
    },
    # Track loaders / dozers — measured by blade or bucket
    "dozer": {
        "small_d4": {  # ~70 hp
            "sand": 60,
            "gravel": 50,
            "common_earth": 45,
            "clay_dry": 40,
            "clay_wet": 30,
            "topsoil": 60,
            "rock_blasted": 20,
            "rock_ripped": 15,
        },
        "medium_d6": {  # ~140 hp
            "sand": 120,
            "gravel": 100,
            "common_earth": 90,
            "clay_dry": 80,
            "clay_wet": 65,
            "topsoil": 120,
            "rock_blasted": 50,
            "rock_ripped": 35,
        },
    },
    # Skid steers
    "skid_steer": {
        "compact": {  # ~60 hp, ~0.5 yd bucket
            "sand": 25,
            "gravel": 20,
            "common_earth": 18,
            "clay_dry": 15,
            "clay_wet": 12,
            "topsoil": 25,
            "rock_blasted": 5,
            "rock_ripped": 5,
        },
    },
}


def equipment_productivity(
    machine: str,
    size: str,
    soil_type: str,
) -> float:
    """Return BCY/hour for (machine, size, soil_type)."""
    machine = machine.lower()
    size = size.lower().replace(" ", "_")
    soil_key = soil_type.lower().replace(" ", "_")

    machines = EQUIPMENT_PRODUCTIVITY.get(machine)
    if machines is None:
        raise ValueError(
            f"Unknown machine {machine!r}. Known: {', '.join(EQUIPMENT_PRODUCTIVITY)}"
        )
    sizes = machines.get(size)
    if sizes is None:
        raise ValueError(
            f"Unknown size {size!r} for {machine}. Known: {', '.join(machines)}"
        )
    if soil_key not in sizes:
        raise ValueError(
            f"Unknown soil type {soil_type!r}. Known: {', '.join(SOIL_TYPES)}"
        )
    return sizes[soil_key]
