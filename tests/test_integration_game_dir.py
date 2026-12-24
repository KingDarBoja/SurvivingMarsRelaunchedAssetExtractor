"""End-to-end integration tests against the installed Surviving Mars: Relaunched directory."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from smr_extractor.cli import main as cli_main
from smr_extractor.extractors import ALL_EXTRACTORS

GAME_DIR = Path(r"D:\Steam\steamapps\common\Project Spark")

pytestmark = pytest.mark.skipif(
    not GAME_DIR.is_dir(), reason="Surviving Mars: Relaunched game directory not installed"
)


def test_full_extraction_end_to_end(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    rc = cli_main(
        [
            "--game-dir",
            str(GAME_DIR),
            "--out",
            str(out_dir),
            "--coord-step",
            "10",
        ]
    )
    assert rc == 0

    # All 23 category files + manifest exist and are valid UTF-8 JSON
    manifest_path = out_dir / "manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["options"]["scaled_values_only"] is True
    assert manifest["options"]["include_obsolete"] is False
    assert set(manifest["dlcs_detected"]) >= {"alan", "norman", "thomas"}

    for ext in ALL_EXTRACTORS:
        p = out_dir / ext.filename
        assert p.is_file(), f"Missing output file: {ext.filename}"
        data = json.loads(p.read_text(encoding="utf-8"))
        assert isinstance(data, dict)

    # Compact default for map_coordinates.json (single line, no indentation)
    coord_text = (out_dir / "map_coordinates.json").read_text(encoding="utf-8")
    assert "\n" not in coord_text.strip()
    coords = json.loads(coord_text)
    assert coords["step_degrees"] == 10
    assert coords["total_coordinates"] == len(coords["coordinates"])
    assert coords["total_coordinates"] > 500

    # Buildings: scaled-only values & ArtificialSun spot-check
    blds_data = json.loads((out_dir / "buildings.json").read_text(encoding="utf-8"))
    blds = {b["id"]: b for b in blds_data["buildings"]}
    assert len(blds) >= 340
    sun = blds["ArtificialSun"]
    assert sun["construction_cost"]["Concrete"] == 200
    assert sun["construction_cost"]["Metals"] == 600
    assert sun["construction_cost"]["Polymers"] == 500
    assert sun["production"]["electricity"] == 600
    assert sun["maintenance"]["resource"] == "Polymers"
    assert sun["maintenance"]["amount"] == 5
    assert sun["consumption"]["max_water_charge"] == 150
    assert len(sun["upgrades"]) == 3
    assert sun["upgrades"][0]["cost"]["Polymers"] == 100
    assert sun["upgrades"][0]["modifiers"][0]["add_value"] == 400
    # DLC building tagging
    assert blds["LawOffice"]["source_dlc"] == "thomas"
    assert blds["ArcSmelter"]["source_dlc"] == "alan"

    # Tech tree: obsolete excluded by default, BatteryCapacity & CoreWater verified
    tech_data = json.loads((out_dir / "tech_tree.json").read_text(encoding="utf-8"))
    assert "legacy_tech_presets" not in tech_data
    assert all(not f["obsolete"] for f in tech_data["fields"])
    nodes = {n["id"]: n for n in tech_data["nodes"]}
    bts = {b["id"]: b for b in tech_data["breakthroughs"]}
    bc = nodes["BatteryCapacity"]
    assert bc["map_pos"] == {"x": 7102, "y": 1920}
    assert set(bc["prerequisites"]) == {"CableDurability", "ResearchAmplification"}
    assert "30%" in bc["description"]
    cw = bts["CoreWater"]
    assert cw["is_breakthrough"] is True
    assert cw["breakthrough_appear_in"] == ["Underground"]
    assert len(cw["parameters"]) == 3

    # Improved tech cleanup: buildinginfo extracted, empty/obsolete excluded, zero leftover tags
    lh = nodes["LowGHydrosynthsis"]
    assert lh["referenced_buildings"] == ["PolymerPlant", "FuelFactory"]
    assert "<buildinginfo" not in lh["description"]
    assert "New Building: Polymer Factory - Produces Polymers" in lh["description"]
    assert "DecommissionProtocol" not in nodes
    assert "Left_Section_Center" not in bts
    assert "5" in nodes["RobotFarmingRoutines"]["description"]
    assert "Water Water" not in nodes["LakeCrafting"]["description"]
    assert "Water of Mars." in nodes["LakeCrafting"]["description"]
    leftover_tags = []
    for t in tech_data["nodes"] + tech_data["breakthroughs"]:
        for fld in ("description", "short_description", "flavor"):
            val = t.get(fld) or ""
            for m in re.finditer(r"<[^>]+>", val):
                leftover_tags.append((t["id"], fld, m.group(0)))
    assert not leftover_tags, f"Unexpected leftover tags: {leftover_tags[:10]}"

    # Maps & landing spots
    maps_data = json.loads((out_dir / "maps.json").read_text(encoding="utf-8"))
    assert len(maps_data["maps"]) == 144
    spots_data = json.loads((out_dir / "landing_spots.json").read_text(encoding="utf-8"))
    assert len(spots_data["landing_spots"]) == 40

    # DLC tagging on sponsors, factions, and crops
    sponsors = {
        s["id"]: s
        for s in json.loads((out_dir / "sponsors.json").read_text(encoding="utf-8"))["sponsors"]
    }
    assert sponsors["AssemblyOfPlanets"]["source_dlc"] == "thomas"
    assert sponsors["PostWorkCollective"]["source_dlc"] == "alan"

    crops_data = json.loads((out_dir / "crops_and_meals.json").read_text(encoding="utf-8"))
    crops = {c["id"]: c for c in crops_data["crops"]}
    assert crops["Quinoa"]["growth_time_sols"] == 1.6
    assert crops["Quinoa"]["output_resources"][0]["amount"] == 26
    assert len(crops_data["meals"]) >= 30

    # Verify other category counts
    laws_data = json.loads((out_dir / "laws_and_policies.json").read_text(encoding="utf-8"))
    assert len(laws_data["laws"]) >= 220
    factions_data = json.loads((out_dir / "factions.json").read_text(encoding="utf-8"))
    assert len(factions_data["factions"]) >= 29
    story_data = json.loads((out_dir / "story_bits.json").read_text(encoding="utf-8"))
    assert len(story_data["story_bits"]) >= 500
    enc_data = json.loads((out_dir / "encyclopedia.json").read_text(encoding="utf-8"))
    assert len(enc_data["articles"]) >= 75
    ach_data = json.loads((out_dir / "achievements.json").read_text(encoding="utf-8"))
    assert len(ach_data["achievements"]) >= 70


def test_include_obsolete_and_spanish_localization(tmp_path: Path) -> None:
    out_dir = tmp_path / "es_out"
    rc = cli_main(
        [
            "--game-dir",
            str(GAME_DIR),
            "--out",
            str(out_dir),
            "--categories",
            "tech_tree,buildings",
            "--lang",
            "Spanish",
            "--include-obsolete",
        ]
    )
    assert rc == 0
    tech_data = json.loads((out_dir / "tech_tree.json").read_text(encoding="utf-8"))
    assert "legacy_tech_presets" in tech_data
    assert len(tech_data["legacy_tech_presets"]) > 200
    assert any(f["obsolete"] for f in tech_data["fields"])
    all_nodes = {n["id"]: n for n in tech_data["nodes"]}
    assert all_nodes["DecommissionProtocol"]["obsolete"] is True
    assert all_nodes["DecommissionProtocol"]["disabled"] is True

    blds = {
        b["id"]: b
        for b in json.loads((out_dir / "buildings.json").read_text(encoding="utf-8"))["buildings"]
    }
    assert blds["ArtificialSun"]["display_name"] != ""
    assert blds["ArtificialSun"]["display_name"] != "Artificial Sun"
