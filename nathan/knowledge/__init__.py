"""Static reference data for excavation work.

The numbers in here are starting-point industry averages — Nathan should
overwrite them with his own crew's measured rates as we collect data. This
module exists so the specialist agents have *something* concrete to ground
their answers on instead of guessing.
"""

from nathan.knowledge.excavation import (
    EQUIPMENT_PRODUCTIVITY,
    SOIL_SWELL_FACTORS,
    SOIL_TYPES,
    soil_swell,
)

__all__ = ["EQUIPMENT_PRODUCTIVITY", "SOIL_SWELL_FACTORS", "SOIL_TYPES", "soil_swell"]
