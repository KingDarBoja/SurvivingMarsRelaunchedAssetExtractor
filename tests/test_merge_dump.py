"""Unit tests for merging optional in-game Lua companion dump snapshots."""

from __future__ import annotations

import json
from pathlib import Path

from smr_extractor.merge_dump import merge_lua_dump


def test_merge_lua_dump_json_and_manifest(tmp_path: Path) -> None:
    out_dir = tmp_path / "output"
    dump_dir = tmp_path / "dump"
    out_dir.mkdir()
    dump_dir.mkdir()

    (out_dir / "map_coordinates.json").write_text(
        json.dumps(
            {
                "coordinates": [
                    {
                        "id": "10S76E",
                        "lat": 10,
                        "lon": 76,
                        "runtime_blank_map": None,
                        "runtime_breakthroughs": None,
                    },
                    {
                        "id": "0N0W",
                        "lat": 0,
                        "lon": 0,
                        "runtime_blank_map": None,
                        "runtime_breakthroughs": None,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    (out_dir / "manifest.json").write_text(
        json.dumps({"options": {"compact": False}}),
        encoding="utf-8",
    )
    (dump_dir / "runtime_map_coordinates.json").write_text(
        json.dumps(
            {
                "coordinates": [
                    {
                        "id": "10S76E",
                        "seed": 123456,
                        "blank_map": "BlankBig_01",
                        "breakthroughs": ["CoreWater", "CryoSleep"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    (dump_dir / "runtime_presets.json").write_text(
        json.dumps({"buildings": {}, "techs": {}}), encoding="utf-8"
    )

    stats = merge_lua_dump(dump_dir, out_dir)
    assert stats["coordinates_matched"] == 1
    assert stats["coordinates_unmatched"] == 1
    assert stats["presets_copied"] is True

    merged = json.loads((out_dir / "map_coordinates.json").read_text(encoding="utf-8"))
    c0 = merged["coordinates"][0]
    assert c0["runtime_blank_map"] == "BlankBig_01"
    assert c0["runtime_breakthroughs"] == ["CoreWater", "CryoSleep"]
    assert c0["runtime_seed"] == 123456
    assert (out_dir / "runtime_presets.json").is_file()

    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["lua_dump_merged"] is True
