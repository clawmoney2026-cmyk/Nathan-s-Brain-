"""Pure-Python tests — no Anthropic API calls, no network. Safe to run anywhere."""

from __future__ import annotations

import math

import pytest

from nathan.knowledge import soil_swell
from nathan.knowledge.excavation import equipment_productivity
from nathan.tools.excavation_calc import (
    apply_soil_swell,
    calc_cut_fill_volume,
    estimate_equipment_hours,
    estimate_truck_loads,
)
from nathan.tools.unit_convert import unit_convert


# ── Cut/fill volume ──


def test_cut_fill_volume_basic() -> None:
    # 40 × 60 × 3 = 7,200 cf = 266.666... CY
    result = calc_cut_fill_volume(40, 60, 3)
    assert result["volume_cubic_feet"] == 7200.00
    assert math.isclose(result["volume_bank_cubic_yards"], 266.67, abs_tol=0.01)


def test_cut_fill_volume_zero_depth() -> None:
    result = calc_cut_fill_volume(40, 60, 0)
    assert result["volume_cubic_feet"] == 0
    assert result["volume_bank_cubic_yards"] == 0


# ── Soil swell ──


def test_swell_common_earth_is_25_percent() -> None:
    assert soil_swell("common_earth") == pytest.approx(1.25)
    # Case + whitespace tolerance
    assert soil_swell("Common Earth") == pytest.approx(1.25)


def test_swell_rock_blasted_is_largest() -> None:
    assert soil_swell("rock_blasted") > soil_swell("common_earth")
    assert soil_swell("rock_blasted") > soil_swell("sand")


def test_apply_swell_round_trip() -> None:
    result = apply_soil_swell(100, "common_earth")
    assert result["loose_cubic_yards"] == pytest.approx(125.0)
    assert result["swell_factor"] == pytest.approx(1.25)


def test_swell_unknown_soil_raises() -> None:
    with pytest.raises(ValueError, match="Unknown soil type"):
        soil_swell("martian_regolith")


# ── Equipment ──


def test_equipment_productivity_lookup() -> None:
    # CAT 320-class (1 CY bucket) in common earth: 60 BCY/hr
    assert equipment_productivity("excavator", "1.0_cy", "common_earth") == 60


def test_estimate_equipment_hours_with_efficiency() -> None:
    # 60 BCY/hr rated, 80% efficiency = 48 effective; 100 BCY / 48 = 2.08 hr
    result = estimate_equipment_hours(100, "excavator", "1.0_cy", "common_earth", 80)
    assert result["effective_bcy_per_hour"] == pytest.approx(48.0)
    assert result["estimated_hours"] == pytest.approx(2.08, abs=0.01)


def test_estimate_equipment_hours_unknown_machine_raises() -> None:
    with pytest.raises(ValueError, match="Unknown machine"):
        estimate_equipment_hours(100, "spaceship", "x", "sand")


# ── Truck loads ──


def test_truck_loads_rounds_up() -> None:
    # 100 CY / 14 CY = 7.14 → 8 loads (last load is partial)
    result = estimate_truck_loads(100)
    assert result["truck_loads"] == 8


def test_truck_loads_exact_fit() -> None:
    # 42 CY / 14 CY = exactly 3
    result = estimate_truck_loads(42)
    assert result["truck_loads"] == 3


# ── Unit conversion ──


def test_unit_convert_length() -> None:
    # 1 yard = 3 feet
    result = unit_convert(1, "yd", "ft")
    assert result["result"] == pytest.approx(3.0)
    assert result["kind"] == "length"


def test_unit_convert_volume() -> None:
    # 1 cubic yard = 27 cubic feet
    result = unit_convert(1, "cy", "cf")
    assert result["result"] == pytest.approx(27.0)
    assert result["kind"] == "volume"


def test_unit_convert_mass_short_ton_to_kg() -> None:
    result = unit_convert(1, "ton", "kg")
    assert result["result"] == pytest.approx(907.18, abs=0.1)


def test_unit_convert_unknown_unit_raises() -> None:
    with pytest.raises(ValueError, match="Unknown unit"):
        unit_convert(1, "smoots", "ft")


# ── End-to-end estimating math ──


def test_full_estimate_pipeline() -> None:
    """A 40x60x3 pad in common earth on a 1-CY excavator should take ~7 hours."""
    cut = calc_cut_fill_volume(40, 60, 3)
    bank_cy = cut["volume_bank_cubic_yards"]
    swell = apply_soil_swell(bank_cy, "common_earth")
    loose_cy = swell["loose_cubic_yards"]
    hours = estimate_equipment_hours(bank_cy, "excavator", "1.0_cy", "common_earth", 80)
    trucks = estimate_truck_loads(loose_cy)

    assert bank_cy == pytest.approx(266.67, abs=0.01)
    assert loose_cy == pytest.approx(333.33, abs=0.01)  # 266.67 * 1.25
    assert hours["estimated_hours"] == pytest.approx(5.56, abs=0.01)  # 266.67 / 48
    assert trucks["truck_loads"] == 24  # ceil(333.33 / 14)
