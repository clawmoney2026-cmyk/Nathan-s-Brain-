"""Static reference data for excavation work.

The numbers in here are starting-point industry averages — Nathan should
overwrite them with his own crew's measured rates as we collect data. This
module exists so the specialist agents have *something* concrete to ground
their answers on instead of guessing.
"""

from nathan.knowledge.brand import (
    ANTI_PATTERNS,
    FONT_BOLD,
    FONT_FAMILY,
    PALETTE,
    PRE_DELIVERY_CHECKLIST,
    TYPE,
    reportlab_styles,
    reportlab_table_style,
)
from nathan.knowledge.excavation import (
    EQUIPMENT_PRODUCTIVITY,
    SOIL_SWELL_FACTORS,
    SOIL_TYPES,
    soil_swell,
)

__all__ = [
    "ANTI_PATTERNS",
    "EQUIPMENT_PRODUCTIVITY",
    "FONT_BOLD",
    "FONT_FAMILY",
    "PALETTE",
    "PRE_DELIVERY_CHECKLIST",
    "SOIL_SWELL_FACTORS",
    "SOIL_TYPES",
    "TYPE",
    "reportlab_styles",
    "reportlab_table_style",
    "soil_swell",
]
