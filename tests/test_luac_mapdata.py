"""Tests for the pure-Python Lua 5.3 bytecode MapData decoder."""

from __future__ import annotations

from pathlib import Path

import pytest

from smr_extractor.core.flpk import FLPKArchive
from smr_extractor.core.luac_mapdata import LuacDecodeError, decode_luac_mapdata

GAME_DIR = Path(r"D:\Steam\steamapps\common\Project Spark")


def test_invalid_signature_rejected() -> None:
    with pytest.raises(LuacDecodeError, match="invalid Lua bytecode signature"):
        decode_luac_mapdata(b"not bytecode", "bad.lua")


@pytest.mark.skipif(not GAME_DIR.is_dir(), reason="Game directory not installed")
def test_decode_all_144_mapdata_files() -> None:
    data_fpk = GAME_DIR / "Packs" / "Data.fpk"
    decoded: dict[str, dict] = {}
    errors: list[tuple[str, str]] = []
    with FLPKArchive(data_fpk) as arc:
        entries = [
            e
            for e in arc.list_entries()
            if e.path.startswith("MapData/") and e.path != "MapData/__load.lua"
        ]
        assert len(entries) == 144
        for entry in entries:
            try:
                raw = arc.read_bytes(entry)
                data = decode_luac_mapdata(raw, entry.path)
                map_name = Path(entry.path).stem
                decoded[map_name] = data
            except Exception as ex:
                errors.append((entry.path, str(ex)))

    assert not errors, f"Failed to decode MapData: {errors[:10]}"
    assert len(decoded) == 144
    assert "BlankBig_01" in decoded
    assert decoded["BlankBig_01"]["IsRandomMap"] is True
    assert "BlankBigTerraceCMix_01" in decoded
    m = decoded["BlankBigTerraceCMix_01"]
    assert isinstance(m["challenge_rating"], int)
    assert isinstance(m["map_altitude"], dict) and "from" in m["map_altitude"]
    assert isinstance(m["type_info"], dict) and "Prefab_Violet" in m["type_info"]
