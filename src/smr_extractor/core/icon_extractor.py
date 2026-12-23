"""Optional icon extractor converting referenced DDS/PNG assets from FLPK packs to PNG."""

from __future__ import annotations

import io
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image

from smr_extractor.config import ExtractorConfig
from smr_extractor.core.flpk import FLPKArchive, FLPKEntry

_IMAGE_EXTS = (".png", ".tga", ".dds", ".jpg", ".jpeg")
_VALID_PREFIXES = ("UI/", "Textures/")


def collect_referenced_icons(data: Any) -> set[str]:
    """Recursively collect unique UI/ and Textures/ image paths from extracted JSON payloads."""
    found: set[str] = set()

    def _walk(obj: Any) -> None:
        if isinstance(obj, str):
            norm = obj.replace("\\", "/")
            if norm.startswith(_VALID_PREFIXES) and norm.lower().endswith(_IMAGE_EXTS):
                found.add(norm)
        elif isinstance(obj, dict):
            for v in obj.values():
                _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)

    _walk(data)
    return found


def _build_candidates(rel_path: str) -> list[str]:
    """Generate normalized archive lookup candidates for a game icon path."""
    norm = rel_path.replace("\\", "/").lstrip("/")
    stem = norm.rsplit(".", 1)[0] if "." in norm else norm
    exts = (".dds", ".png", ".tga", ".jpg")
    candidates: list[str] = []
    # Exact path first, then swapped extensions
    candidates.append(norm)
    for ext in exts:
        cand = stem + ext
        if cand != norm:
            candidates.append(cand)
    return candidates


def _index_archive(
    archive: FLPKArchive,
    strip_prefix: str = "",
) -> dict[str, tuple[FLPKArchive, FLPKEntry]]:
    idx: dict[str, tuple[FLPKArchive, FLPKEntry]] = {}
    prefix_lower = strip_prefix.lower()
    for entry in archive.list_entries():
        key = entry.path.lower()
        idx[key] = (archive, entry)
        if prefix_lower and not key.startswith(prefix_lower):
            idx[prefix_lower + key] = (archive, entry)
    return idx


def _convert_dds_to_png(
    raw: bytes,
    dst_png: Path,
    hgimgcvt_path: Path | None = None,
) -> str:
    """Convert raw image bytes (DDS/PNG/TGA) into a PNG file. Returns status tag."""
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        dst_png.parent.mkdir(parents=True, exist_ok=True)
        dst_png.write_bytes(raw)
        return "png"

    # Try Pillow first (handles BC1/BC3/BC7/DX10 in Pillow 11+)
    try:
        with Image.open(io.BytesIO(raw)) as img:
            dst_png.parent.mkdir(parents=True, exist_ok=True)
            img.save(dst_png, format="PNG")
            return "png"
    except Exception:
        pass

    # Fallback: Haemimont's bundled hgimgcvt.exe converter
    if hgimgcvt_path is not None and hgimgcvt_path.is_file():
        dst_png.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmpdir:
            src_dds = Path(tmpdir) / "icon.dds"
            src_dds.write_bytes(raw)
            proc = subprocess.run(
                [str(hgimgcvt_path), str(src_dds), str(dst_png)],
                capture_output=True,
                timeout=15,
            )
            if proc.returncode == 0 and dst_png.is_file():
                return "png"

    # Last-resort fallback: preserve original .dds alongside intended path
    dds_path = dst_png.with_suffix(".dds")
    dds_path.parent.mkdir(parents=True, exist_ok=True)
    dds_path.write_bytes(raw)
    return "dds_fallback"


def extract_referenced_icons(
    config: ExtractorConfig,
    icon_paths: set[str],
) -> dict[str, Any]:
    """Unpack and convert referenced UI/DLC icons to <output_dir>/icons/<path>.png."""
    icons_dir = config.output_dir / "icons"
    hgimgcvt = config.hgimgcvt_path if config.hgimgcvt_path.is_file() else None

    archives: list[FLPKArchive] = []
    index: dict[str, tuple[FLPKArchive, FLPKEntry]] = {}

    try:
        # Precedence: DLC archives override base Packs/UI.fpk and Packs/Textures.fpk
        ui_fpk = config.packs_dir / "UI.fpk"
        if ui_fpk.is_file():
            arc = FLPKArchive(ui_fpk)
            archives.append(arc)
            index.update(_index_archive(arc, strip_prefix="UI/"))

        tex_fpk = config.packs_dir / "Textures.fpk"
        if tex_fpk.is_file():
            arc = FLPKArchive(tex_fpk)
            archives.append(arc)
            index.update(_index_archive(arc, strip_prefix="Textures/"))

        for dlc_id in config.active_dlcs():
            dlc_fpk = config.dlc_packs_dir / f"{dlc_id}.fpk"
            if dlc_fpk.is_file():
                arc = FLPKArchive(dlc_fpk)
                archives.append(arc)
                index.update(_index_archive(arc))

        extracted_png = 0
        extracted_dds = 0
        missing: list[str] = []

        for rel_path in sorted(icon_paths):
            match: tuple[FLPKArchive, FLPKEntry] | None = None
            for cand in _build_candidates(rel_path):
                hit = index.get(cand.lower())
                if hit is not None:
                    match = hit
                    break
            if match is None:
                missing.append(rel_path)
                continue

            arc, entry = match
            raw = arc.read_bytes(entry)
            stem_rel = rel_path.rsplit(".", 1)[0]
            dst_png = icons_dir / f"{stem_rel}.png"
            status = _convert_dds_to_png(raw, dst_png, hgimgcvt_path=hgimgcvt)
            if status == "png":
                extracted_png += 1
            else:
                extracted_dds += 1

        return {
            "referenced": len(icon_paths),
            "extracted_png": extracted_png,
            "extracted_dds_fallback": extracted_dds,
            "missing_count": len(missing),
            "missing_sample": missing[:25],
            "output_dir": str(icons_dir),
        }
    finally:
        for arc in archives:
            arc.close()
