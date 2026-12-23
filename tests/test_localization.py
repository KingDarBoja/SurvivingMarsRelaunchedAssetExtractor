"""Unit tests for localization resolution and Sol markup cleaning."""

from __future__ import annotations

from pathlib import Path

import pytest

from smr_extractor.core.localization import LocalizationTable, LocalizedText, clean_sol_markup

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
