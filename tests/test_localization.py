"""Unit tests for localization resolution and Sol markup cleaning."""

from __future__ import annotations

from pathlib import Path

import pytest

from smr_extractor.core.localization import (
    LocalizationTable,
    LocalizedText,
    clean_sol_markup,
    extract_buildinginfo_refs,
)

GAME_DIR = Path(r"D:\Steam\steamapps\common\Project Spark")


def test_clean_sol_markup_params_and_tags() -> None:
    raw = (
        "Increases <em>Battery</em> capacity by <percent(capacity)> "
        "and adds +<power(add_val)> power. <red>Warning!</red><newline>"
        "<bullet>Requires <res_icon('Polymers')>"
    )
    cleaned = clean_sol_markup(raw, params={"capacity": 30, "add_val": 400000})
    assert cleaned == (
        "Increases Battery capacity by 30% and adds +400 power. Warning!\n"
        "• Requires Polymers"
    )


def test_clean_sol_markup_percent_abs_and_names() -> None:
    raw = "Malfunctions <percent(abs(dur))> less often with <name('PolicyDef','Economy')>."
    cleaned = clean_sol_markup(
        raw,
        params={"dur": -50},
        preset_names={("PolicyDef", "Economy"): "Economic Policy"},
    )
    assert cleaned == "Malfunctions 50% less often with Economic Policy."


def test_clean_sol_markup_tech_tags_and_buildinginfo() -> None:
    raw = (
        "New Building: <em>Polymer Factory</em> (<buildinginfo('PolymerPlant')>) - "
        "Produces Polymers.\n"
        "New Building: <em>Fuel Refinery</em> (<buildinginfo('FuelFactory')>) - "
        "Produces Fuel."
    )
    assert extract_buildinginfo_refs(raw) == ["PolymerPlant", "FuelFactory"]
    assert clean_sol_markup(raw) == (
        "New Building: Polymer Factory - Produces Polymers.\n"
        "New Building: Fuel Refinery - Produces Fuel."
    )

    rich = (
        "<if(is_sponsor('ESA'))><em>Low-G Lab</em>, </if>"
        "Gain <percentWithSign(bonus)>, save <abs(cost)> Compute, "
        "+<Stat(comfort,'Comfort')>, +<resource(3000,'VegetationTP')> "
        "(<icon_TemperatureTP_alt>)."
    )
    assert (
        clean_sol_markup(rich, params={"bonus": 50, "cost": -1, "comfort": 5000})
        == "Low-G Lab, Gain +50%, save 1 Compute, +5 Comfort, +3 Vegetation (Temperature)."
    )
    assert (
        clean_sol_markup("improves <icon_WaterTP_alt> <em>Water</em> of Mars.")
        == "improves Water of Mars."
    )
    assert (
        clean_sol_markup("improves <em>Water</em> <icon_WaterTP_alt> of Mars.")
        == "improves Water of Mars."
    )


def test_csv_translation_precedence() -> None:
    csv_text = (
        "ID,Text,Translation\n"
        "100,English Text,Texto Español\n"
        "200,Only English,\n"
    )
    table = LocalizationTable.from_csv_text(csv_text, language="Spanish")
    assert table.resolve(LocalizedText(100, "Fallback")) == "Texto Español"
    assert table.resolve(LocalizedText(200, "Fallback")) == "Only English"
    assert table.resolve(LocalizedText(999, "Fallback")) == "Fallback"
    assert table.resolve(LocalizedText(100, "Fallback"), text_mode="both") == {
        "loc_id": 100,
        "text": "Texto Español",
        "raw": "Texto Español",
    }
    assert table.resolve(LocalizedText(None, "Raw Lit", untranslated=True)) == "Raw Lit"


@pytest.mark.skipif(not GAME_DIR.is_dir(), reason="Game directory not installed")
def test_live_english_and_spanish_localization() -> None:
    en = LocalizationTable.load_for_game(GAME_DIR / "Local", "English")
    es = LocalizationTable.load_for_game(GAME_DIR / "Local", "Spanish")
    assert len(en) > 25000
    assert len(es) > 25000
    assert en.lookup(5010) == "Artificial Sun"
    assert es.lookup(5010) != ""
