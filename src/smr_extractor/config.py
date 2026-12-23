"""Configuration, paths, DLC metadata, and game unit scaling helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

SCHEMA_VERSION = "1.0.0"

DEFAULT_GAME_DIR = Path(r"D:\Steam\steamapps\common\Project Spark")

# Deterministic load/merge order matching Haemimont's DLC release order
KNOWN_DLC_ORDER: tuple[str, ...] = ("alan", "norman", "thomas")

DLC_NAMES: dict[str, str] = {
    "base": "Base Game",
    "alan": "Machine Utopia",
    "norman": "Feeding The Future",
    "thomas": "Interplanetary Codex",
}

# Verified scale constants from ModTools/Src/Lua/__const.lua (group = "Scale")
SCALE_RESOURCES = 1000
SCALE_SOIL = 100
SCALE_STAT = 1000
SCALE_TERRAFORMING = 1000
SCALE_HOURS = 30000
SCALE_SOLS = 720000
SCALE_METERS = 100
SCALE_MIL = 1_000_000

TextMode = Literal["clean", "both", "raw"]
CoordFormat = Literal["json", "ndjson"]


def scale_number(value: int | float | None, divisor: int | float = SCALE_RESOURCES) -> int | float | None:
    """Return a clean scaled number (int when exact, rounded float otherwise)."""
    if value is None:
        return None
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return value  # type: ignore[return-value]
    if value == 0:
        return 0
    if isinstance(value, int) and isinstance(divisor, int) and value % divisor == 0:
        return value // divisor
    scaled = value / divisor
    if scaled.is_integer():
        return int(scaled)
    return round(scaled, 4)


@dataclass(slots=True)
class ExtractorConfig:
    """Runtime configuration for an extraction run."""

    game_dir: Path
    output_dir: Path = Path("output")
    language: str = "English"
    dlcs: list[str] | None = None
    categories: list[str] | None = None
    text_mode: TextMode = "clean"
    coord_step: int = 1
    coord_format: CoordFormat = "json"
    skip_coordinates: bool = False
    include_obsolete: bool = False
    extract_icons: bool = False
    compact: bool = False
    indent: int = 2

    def __post_init__(self) -> None:
        self.game_dir = Path(self.game_dir)
        self.output_dir = Path(self.output_dir)
        if self.coord_step < 1 or self.coord_step > 70:
            raise ValueError(f"coord_step must be between 1 and 70, got {self.coord_step}")

    @property
    def modtools_dir(self) -> Path:
        return self.game_dir / "ModTools"

    @property
    def modtools_src_dir(self) -> Path:
        return self.modtools_dir / "Src"

    @property
    def data_dir(self) -> Path:
        return self.modtools_src_dir / "Data"

    @property
    def dlc_src_dir(self) -> Path:
        return self.modtools_src_dir / "DLC"

    @property
    def lua_dir(self) -> Path:
        return self.modtools_src_dir / "Lua"

    @property
    def packs_dir(self) -> Path:
        return self.game_dir / "Packs"

    @property
    def dlc_packs_dir(self) -> Path:
        return self.game_dir / "DLC"

    @property
    def local_dir(self) -> Path:
        return self.game_dir / "Local"

    @property
    def hgimgcvt_path(self) -> Path:
        return self.modtools_dir / "hgimgcvt.exe"

    @property
    def modtools_game_csv(self) -> Path:
        return self.modtools_dir / "game.csv"

    def validate_game_dir(self) -> None:
        """Raise FileNotFoundError if required game directories are missing."""
        if not self.game_dir.is_dir():
            raise FileNotFoundError(f"Game directory not found: {self.game_dir}")
        if not self.data_dir.is_dir():
            raise FileNotFoundError(
                f"ModTools/Src/Data not found under game directory: {self.data_dir}"
            )
        if not self.packs_dir.is_dir():
            raise FileNotFoundError(
                f"Packs directory not found under game directory: {self.packs_dir}"
            )

    def detect_dlcs(self) -> list[str]:
        """Return installed DLC IDs in deterministic load order."""
        if not self.dlc_src_dir.is_dir():
            return []
        present = {p.name for p in self.dlc_src_dir.iterdir() if p.is_dir()}
        ordered = [d for d in KNOWN_DLC_ORDER if d in present]
        extras = sorted(present - set(KNOWN_DLC_ORDER))
        return ordered + extras

    def active_dlcs(self) -> list[str]:
        """Return the ordered list of DLC IDs enabled for this run."""
        detected = self.detect_dlcs()
        if self.dlcs is None:
            return detected
        requested = {d.lower() for d in self.dlcs if d.lower() != "base"}
        return [d for d in detected if d.lower() in requested]

    def dlc_presets_dir(self, dlc_id: str) -> Path:
        return self.dlc_src_dir / dlc_id / "Presets"

    def dlc_code_dir(self, dlc_id: str) -> Path:
        return self.dlc_src_dir / dlc_id / "Code"
