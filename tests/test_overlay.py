"""Unit tests for planetary overlay coordinate math."""

from __future__ import annotations

from smr_extractor.core.overlay import (
    calc_value_in_quarters,
    format_coord_id,
    map_altitude_value,
    map_challenge_rating_to_difficulty,
    map_temperature_value,
    mul_div_round,
    overlay_altitude_value,
)


def test_mul_div_round_and_altitude() -> None:
    assert mul_div_round(0, 29429, 255) == 0
    assert mul_div_round(255, 29429, 255) == 29429
    assert mul_div_round(1, 2, 4) == 1  # half rounds away from zero
    assert mul_div_round(-1, 2, 4) == -1
    assert map_altitude_value(0) == -8200
    assert map_altitude_value(255) == 21229
    assert overlay_altitude_value(map_altitude_value(128)) == 128


def test_temperature_quarters_and_difficulty() -> None:
    assert map_temperature_value(0) == -100
    assert map_temperature_value(255) == -1
    assert calc_value_in_quarters(0) == 1
    assert calc_value_in_quarters(60) == 1
    assert calc_value_in_quarters(61) == 2
    assert calc_value_in_quarters(95) == 2
    assert calc_value_in_quarters(96) == 3
    assert calc_value_in_quarters(140) == 3
    assert calc_value_in_quarters(141) == 4
    assert calc_value_in_quarters(255) == 4

    assert map_challenge_rating_to_difficulty(59) == "Relatively Flat"
    assert map_challenge_rating_to_difficulty(60) == "Rough"
    assert map_challenge_rating_to_difficulty(100) == "Steep"
    assert map_challenge_rating_to_difficulty(140) == "Mountainous"


def test_format_coord_id() -> None:
    assert format_coord_id(-41, -111) == "41N111W"
    assert format_coord_id(10, 76) == "10S76E"
    assert format_coord_id(0, 0) == "0N0W"
