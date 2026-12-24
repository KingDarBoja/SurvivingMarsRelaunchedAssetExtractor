"""Unit and full-corpus tests for the sandboxed Lua preset parser."""

from __future__ import annotations

from pathlib import Path

import pytest

from smr_extractor.core.localization import LocalizedText
from smr_extractor.core.lua_parser import (
    DefineConstNode,
    LuaBox,
    LuaColor,
    LuaFunction,
    LuaPoint,
    LuaRange,
    LuaSet,
    PlaceObjNode,
    parse_lua_file,
    parse_lua_table_assignment,
)

GAME_DIR = Path(r"D:\Steam\steamapps\common\Project Spark")


def test_place_obj_named_and_nested_positional_pairs() -> None:
    src = """
    -- Header comment
    PlaceObj('Tech', {
        DisplayName = T(776526982245, --[[Tech BatteryCapacity DisplayName]] "High-Density Cell Architecture"),
        MapPos = point(7102, 1920),
        Parameters = {
            PlaceObj('PresetParamPercent', {
                'Name', "capacity",
                'Value', 30,
            }),
        },
        OnResearched = function (self, research, first_time)
            for i = 1, 3 do
                if i == 2 then
                    print("end inside string")
                end
            end
        end,
        breakthrough_appear_in = set( "Underground" ),
        tilt = range(-10, 20),
        bounds = box(0, 0, 100, 200),
        tint = RGBA(10, 20, 30, 255),
        group = "Hi_tech_3",
        id = "BatteryCapacity",
        PlaceObj('Effect_ModifyLabel', {
            Label = "BatteryStorage",
            Percent = -50,
        }),
    })
    """
    nodes = parse_lua_file(src)
    assert len(nodes) == 1
    tech = nodes[0]
    assert isinstance(tech, PlaceObjNode)
    assert tech.class_name == "Tech"
    assert tech.fields["id"] == "BatteryCapacity"
    assert isinstance(tech.fields["DisplayName"], LocalizedText)
    assert tech.fields["DisplayName"].loc_id == 776526982245
    assert tech.fields["MapPos"] == LuaPoint(7102, 1920)
    assert tech.fields["breakthrough_appear_in"] == LuaSet(["Underground"])
    assert tech.fields["tilt"] == LuaRange(-10, 20)
    assert tech.fields["bounds"] == LuaBox(0, 0, 100, 200)
    assert tech.fields["tint"] == LuaColor(10, 20, 30, 255)
    assert isinstance(tech.fields["OnResearched"], LuaFunction)
    assert 'print("end inside string")' in tech.fields["OnResearched"].source
    param = tech.fields["Parameters"][0]
    assert param.fields == {"Name": "capacity", "Value": 30}
    assert len(tech.children) == 1
    assert tech.children[0].class_name == "Effect_ModifyLabel"
    assert tech.children[0].fields["Percent"] == -50


def test_define_const_and_named_table() -> None:
    src = """
    DefineConst{
        group = "Scale",
        id = "Resources",
        value = 1000,
    }
    MarsLocales = {
        [2] = T(1082, "South Cap"),
        [32] = T(1094, "Olympus Mons"),
    }
    """
    nodes = parse_lua_file(src)
    assert len(nodes) == 1
    assert isinstance(nodes[0], DefineConstNode)
    assert nodes[0].fields["id"] == "Resources"
    assert nodes[0].fields["value"] == 1000

    locales = parse_lua_table_assignment(src, "MarsLocales")
    assert isinstance(locales, dict)
    assert locales[2].text == "South Cap"
    assert locales[32].text == "Olympus Mons"


def test_parse_dotted_lua_table_assignment() -> None:
    src = """
    const.ColonistSpecialization = {
        ["botanist"] = { display_name = T(3865, "Botanist"), sort_key = 7000 },
        ["geologist"] = { display_name = T(3859, "Geologist"), sort_key = 5000 },
    }
    """
    specs = parse_lua_table_assignment(src, "const.ColonistSpecialization")
    assert isinstance(specs, dict)
    assert specs["botanist"]["sort_key"] == 7000
    assert specs["geologist"]["display_name"].text == "Geologist"


def test_place_obj_nil_body_and_expressions() -> None:
    src = """
    PlaceObj('RewardFunding', nil)
    PlaceObj('Test', {
        dist = 256 * guim,
        half = 1000 / 2,
        label = "foo" .. "_" .. "bar",
        neg = -42,
    })
    """
    nodes = parse_lua_file(src)
    assert len(nodes) == 2
    assert nodes[0].fields == {}
    assert nodes[1].fields == {
        "dist": 25600,
        "half": 500,
        "label": "foo_bar",
        "neg": -42,
    }


@pytest.mark.skipif(not GAME_DIR.is_dir(), reason="Game directory not installed")
def test_full_game_data_and_dlc_corpus_parses_cleanly() -> None:
    roots = [
        GAME_DIR / "ModTools" / "Src" / "Data",
        GAME_DIR / "ModTools" / "Src" / "DLC" / "alan" / "Presets",
        GAME_DIR / "ModTools" / "Src" / "DLC" / "norman" / "Presets",
        GAME_DIR / "ModTools" / "Src" / "DLC" / "thomas" / "Presets",
    ]
    errors: list[tuple[str, str]] = []
    file_count = 0
    node_count = 0
    for root in roots:
        for lua_path in root.rglob("*.lua"):
            # Skip XDef UI templates and SoundPreset/FX/Particle files to keep test snappy?
            # Actually parse ALL of them to prove zero parser gaps!
            file_count += 1
            text = lua_path.read_text(encoding="utf-8", errors="replace")
            try:
                nodes = parse_lua_file(text)
                node_count += len(nodes)
            except Exception as ex:
                errors.append((str(lua_path.relative_to(GAME_DIR)), str(ex)))
    assert file_count > 1000
    assert not errors, f"{len(errors)} parse errors, first 10: {errors[:10]}"
    assert node_count > 5000
