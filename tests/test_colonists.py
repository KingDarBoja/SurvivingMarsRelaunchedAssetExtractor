"""Integration tests for the colonists category extractor and portrait icon conversion."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from smr_extractor.cli import main as cli_main

GAME_DIR = Path(r"D:\Steam\steamapps\common\Project Spark")


@pytest.mark.skipif(not GAME_DIR.is_dir(), reason="Game directory not installed")
def test_colonists_extractor_and_portraits(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    rc = cli_main(
        [
            "--game-dir",
            str(GAME_DIR),
            "--out",
            str(out_dir),
            "--categories",
            "colonists",
            "--extract-icons",
        ]
    )
    assert rc == 0

    data = json.loads((out_dir / "colonists.json").read_text(encoding="utf-8"))

    # Specializations
    specs = {s["id"]: s for s in data["specializations"]}
    assert set(specs) == {
        "botanist",
        "engineer",
        "geologist",
        "medic",
        "scientist",
        "security",
        "none",
        "Tourist",
    }
    bot = specs["botanist"]
    assert bot["display_name"] == "Botanist"
    assert bot["display_name_plural"] == "Botanists"
    assert bot["add_interest"] == "interestLuxury"
    assert bot["remove_interest"] == "interestSocial"
    assert bot["default_interests"] == [
        "interestRelaxation",
        "interestShopping",
        "interestLuxury",
    ]
    assert bot["icon"] == "UI/IconsRemaster/Colonists/Malebotanist.tga"
    assert "Farm" in bot["workplaces"]

    # Age groups
    ages = {a["id"]: a for a in data["age_groups"]}
    assert len(ages) == 5
    assert ages["Child"]["min_age_sols"] == 0
    assert ages["Youth"]["min_age_sols"] == 6
    assert ages["Youth"]["applicant_weight"] == 15
    assert ages["Adult"]["min_age_sols"] == 11
    assert ages["Adult"]["applicant_weight"] == 60
    assert ages["Middle Aged"]["min_age_sols"] == 31
    assert ages["Middle Aged"]["applicant_weight"] == 20
    assert ages["Senior"]["min_age_sols"] == 61
    assert ages["Senior"]["applicant_weight"] == 5

    # Interests
    interests = data["interests"]
    assert len(interests) == 13
    assert sum(1 for i in interests if i["is_base_interest"]) == 3

    # Work types (scaled by 1000)
    wts = {w["id"]: w for w in data["work_types"]}
    assert len(wts) == 7
    assert wts["Corporate"]["comfort"] == -5
    assert wts["Corporate"]["health"] == -5
    assert wts["Corporate"]["morale"] == -5
    assert wts["Corporate"]["sanity"] == -5
    assert wts["Mental"]["sanity"] == -10

    # Stats impacts (scaled by 1000)
    rest = {r["id"]: r for r in data["stats_impacts"]["rest"]}
    work_end = data["stats_impacts"]["work_end"]
    assert len(rest) >= 25
    assert rest["MoraleComfortHigh"]["morale"] == 10
    assert len(work_end) >= 15

    # Death reasons
    deaths = {d["id"]: d for d in data["death_reasons"]}
    assert len(deaths) >= 18
    assert deaths["DustSickness"]["display_name"] == "Dust Sickness"

    # Portrait icon extracted and converted from .tga/.dds -> .png
    portrait = out_dir / "icons" / "UI" / "IconsRemaster" / "Colonists" / "Malebotanist.png"
    assert portrait.is_file()
    assert portrait.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
