"""Unit tests for the native FLPK v1 archive reader."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from smr_extractor.core.flpk import (
    FLAG_COMPRESSED,
    FLAG_DIR,
    FLAG_FILE_UNCOMPRESSED,
    FLPKArchive,
    FLPKError,
    decompress_zstd_chunks,
)

GAME_DIR = Path(r"D:\Steam\steamapps\common\Project Spark")


def _build_synthetic_flpk(tmp_path: Path, files: dict[str, bytes]) -> Path:
    """Build a minimal uncompressed flat FLPK v1 archive for unit testing."""
    dir_buf = bytearray()
    data_buf = bytearray()

    # Calculate directory size first so absolute file offsets are accurate
    entry_sizes = sum(12 + len(name.encode("utf-8")) + 4 for name in files)
    data_base = 32 + entry_sizes

    for name, payload in files.items():
        name_b = name.encode("utf-8")
        abs_off = data_base + len(data_buf)
        dir_buf.extend(abs_off.to_bytes(6, "little"))
        dir_buf.append(FLAG_FILE_UNCOMPRESSED)
        dir_buf.append(len(name_b))
        dir_buf.extend(struct.pack("<I", len(payload)))
        dir_buf.extend(name_b)
        dir_buf.extend(b"\x00\x00\x00\x00")
        data_buf.extend(payload)

    hdr = struct.pack("<4sIIQIII", b"FLPK", 32, 1, 32, len(dir_buf), len(dir_buf), 4)
    out = tmp_path / "test.fpk"
    out.write_bytes(hdr + dir_buf + data_buf)
    return out


def test_synthetic_flpk_read_and_find(tmp_path: Path) -> None:
    fpk = _build_synthetic_flpk(
        tmp_path,
        {"hello.txt": b"Martian hello", "data.bin": b"\x00\x01\x02\x03"},
    )
    with FLPKArchive(fpk) as arc:
        assert len(arc) == 2
        assert arc.has("hello.txt")
        assert arc.find("HELLO.TXT") is not None
        assert arc.read_text("hello.txt") == "Martian hello"
        assert arc.read_bytes("data.bin") == b"\x00\x01\x02\x03"
        assert arc.find("missing.txt") is None
        with pytest.raises(KeyError):
            arc.read_bytes("missing.txt")


def test_synthetic_nested_dir_flpk(tmp_path: Path) -> None:
    payload = b"nested content"
    sub_name = b"leaf.txt"
    sub_entry = bytearray()
    sub_entry_len = 12 + len(sub_name) + 4
    root_name = b"sub"
    root_entry_len = 12 + len(root_name) + 4
    dir_total = root_entry_len + sub_entry_len
    data_offset = 32 + dir_total

    root_entry = bytearray()
    root_entry.extend(root_entry_len.to_bytes(6, "little"))
    root_entry.append(FLAG_DIR)
    root_entry.append(len(root_name))
    root_entry.extend(struct.pack("<I", sub_entry_len))
    root_entry.extend(root_name)
    root_entry.extend(b"\x00\x00\x00\x00")

    sub_entry.extend(data_offset.to_bytes(6, "little"))
    sub_entry.append(FLAG_FILE_UNCOMPRESSED)
    sub_entry.append(len(sub_name))
    sub_entry.extend(struct.pack("<I", len(payload)))
    sub_entry.extend(sub_name)
    sub_entry.extend(b"\x00\x00\x00\x00")

    hdr = struct.pack("<4sIIQIII", b"FLPK", 32, 1, 32, dir_total, root_entry_len, 4)
    fpk = tmp_path / "nested.fpk"
    fpk.write_bytes(hdr + root_entry + sub_entry + payload)

    with FLPKArchive(fpk) as arc:
        assert len(arc) == 1
        assert arc.read_text("sub\\leaf.txt") == "nested content"


def test_decompress_zstd_raw_chunk_fallback() -> None:
    # Uncompressed chunk inside a ZSTD wrapper (does not start with 28 B5 2F FD)
    payload = b"RAWCHUNKDATA1234"
    raw = struct.pack("<4sIII", b"ZSTD", len(payload), 0x40000, 16) + payload
    assert decompress_zstd_chunks(raw) == payload


def test_invalid_magic_rejected(tmp_path: Path) -> None:
    bad = tmp_path / "bad.fpk"
    bad.write_bytes(b"HPK!" + b"\x00" * 64)
    with pytest.raises(FLPKError, match="Invalid FLPK magic"):
        FLPKArchive(bad)


@pytest.mark.skipif(not GAME_DIR.is_dir(), reason="Game directory not installed")
def test_live_english_and_textures_fpk() -> None:
    with FLPKArchive(GAME_DIR / "Local" / "English.fpk") as arc:
        entry = arc.find("CurrentLanguage/Game.csv")
        assert entry is not None
        assert entry.is_compressed
        data = arc.read_bytes(entry)
        assert data.startswith(b"ID,Text,Translation")
        assert data.count(b"\n") > 30000

    with FLPKArchive(GAME_DIR / "Packs" / "Textures.fpk") as arc:
        topo = arc.find("Misc/Overlays/MarsTopography.png")
        locales = arc.find("Misc/Overlays/MarsLocales.png")
        assert topo is not None and not topo.is_compressed
        assert locales is not None and (locales.flags & FLAG_COMPRESSED)
        assert arc.read_bytes(topo).startswith(b"\x89PNG\r\n\x1a\n")
        assert arc.read_bytes(locales).startswith(b"\x89PNG\r\n\x1a\n")
