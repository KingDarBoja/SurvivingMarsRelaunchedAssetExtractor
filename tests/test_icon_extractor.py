"""Unit and live tests for optional icon extraction (DDS -> PNG)."""

from __future__ import annotations

from pathlib import Path

import pytest

from smr_extractor.config import ExtractorConfig
from smr_extractor.core.icon_extractor import collect_referenced_icons, extract_referenced_icons

GAME_DIR = Path(r"D:\Steam\steamapps\common\Project Spark")


def test_collect_referenced_icons() -> None:
    payload = {
        "icon": "UI/IconsRemaster/Buildings/artificial_sun.png",
        "nested": [
            {"image": "UI/Icons/Research/core_water.png"},
            {"other": "not/an/icon.txt"},
            {"tex": "Textures/Misc/Overlays/MarsTopography.png"},
        ],
    }
    found = collect_referenced_icons(payload)
    assert found == {
        "UI/IconsRemaster/Buildings/artificial_sun.png",
        "UI/Icons/Research/core_water.png",
        "Textures/Misc/Overlays/MarsTopography.png",
    }


@pytest.mark.skipif(not GAME_DIR.is_dir(), reason="Game directory not installed")
def test_extract_ui_and_dlc_icons_to_png(tmp_path: Path) -> None:
    cfg = ExtractorConfig(game_dir=GAME_DIR, output_dir=tmp_path, extract_icons=True)
    targets = {
        "UI/IconsRemaster/Buildings/artificial_sun.png",
        "UI/Icons/Research/high_density_cell_architecture.png",
        "UI/IconsRemaster/Buildings/law_office.png",
    }
    stats = extract_referenced_icons(cfg, targets)
    assert stats["referenced"] == 3
    assert stats["extracted_png"] == 3
    assert stats["missing_count"] == 0
    for rel in targets:
        out_png = tmp_path / "icons" / rel
        assert out_png.is_file()
        assert out_png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
