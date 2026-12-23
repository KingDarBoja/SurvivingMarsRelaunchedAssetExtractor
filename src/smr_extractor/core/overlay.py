"""Planetary overlay sampler porting PlanetUI.lua and PreGameMenus.lua coordinate math."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from PIL import Image

from smr_extractor.core.flpk import FLPKArchive

# Quarter rating thresholds from ModTools/Src/Lua/UI/PreGameMenus.lua
_LIMIT_VALUES = (60, 95, 140, 256)

# Active overlay PNGs referenced by LandingSiteObject in ModTools/Src/Lua/UI/PlanetUI.lua
# Keys are matched against Textures.fpk (which strips the leading "Textures/" prefix)
OVERLAY_FILES: dict[str, str] = {
    "TerrainType": "Misc/Overlays/MarsTerrainType.png",
    "Altitude": "Misc/Overlays/MarsTopography.png",
    "Metals": "Misc/Overlays/MarsIron.png",
    "Concrete": "Misc/Overlays/MarsRegolith.png",
    "Water": "Misc/Overlays/MarsWater.png",
    "Temperature": "Misc/Overlays/MarsTemperature.png",
    "DustDevils": "Misc/Overlays/MarsTopography.png",
    "DustStorm": "Misc/Overlays/MarsDust.png",
    "Meteor": "Misc/Overlays/MarsMeteors.png",
    "ColdWave": "Misc/Overlays/MarsTemperature.png",
    "Locales": "Misc/Overlays/MarsLocales.png",
}


def mul_div_round(a: int, b: int, c: int) -> int:
    """Integer half-away-from-zero rounding matching Haemimont's MulDivRound(a, b, c)."""
    if c == 0:
        raise ZeroDivisionError("MulDivRound divisor cannot be zero")
    prod = a * b
    if (prod >= 0) == (c >= 0):
        return (abs(prod) + abs(c) // 2) // abs(c)
    return -((abs(prod) + abs(c) // 2) // abs(c))


def map_altitude_value(raw_val: int) -> int:
    """Convert overlay red-channel [0, 255] to Martian altitude in meters."""
    return mul_div_round(raw_val, 29429, 255) - 8200


def overlay_altitude_value(altitude_m: int) -> int:
    """Convert Martian altitude in meters back to overlay scale [0, 255]."""
    return mul_div_round(altitude_m + 8200, 255, 29429)


def map_temperature_value(raw_val: int) -> int:
    """Convert overlay red-channel [0, 255] to temperature [-100, -1] degrees Celsius."""
    return -(100 - mul_div_round(raw_val, 99, 255))


def calc_value_in_quarters(val: int) -> int:
    """Convert a [0, 255] resource or threat value to a 1..4 bar rating."""
    for idx, limit in enumerate(_LIMIT_VALUES, start=1):
        if val <= limit:
            return idx
    return 4


def map_challenge_rating_to_difficulty(rating: int) -> str:
    """Convert a MapData challenge_rating integer to its topography label."""
    if rating <= 59:
        return "Relatively Flat"
    if rating <= 99:
        return "Rough"
    if rating <= 139:
        return "Steep"
    return "Mountainous"


def format_coord_id(lat: int, lon: int) -> str:
    """Format latitude/longitude matching PlanetFormatCoordsToPrompt (positive=S,E)."""
    lat_dir = "S" if lat > 0 else "N"
    lon_dir = "E" if lon > 0 else "W"
    return f"{abs(lat)}{lat_dir}{abs(lon)}{lon_dir}"


class OverlaySampler:
    """Fast in-memory sampler for Mars planetary overlay PNGs inside Packs/Textures.fpk."""

    def __init__(self, grids: dict[str, tuple[int, int, bytes]]) -> None:
        # Maps overlay id -> (width, height, red-channel flat bytes)
        self._grids = grids

    @classmethod
    def from_textures_fpk(cls, textures_fpk: Path) -> OverlaySampler:
        """Load and decode all active Mars overlay grids from Packs/Textures.fpk."""
        loaded_by_file: dict[str, tuple[int, int, bytes]] = {}
        grids: dict[str, tuple[int, int, bytes]] = {}
        with FLPKArchive(textures_fpk) as arc:
            for prop_id, rel_path in OVERLAY_FILES.items():
                if rel_path not in loaded_by_file:
                    png_bytes = arc.read_bytes(rel_path)
                    with Image.open(io.BytesIO(png_bytes)) as img:
                        rgb = img.convert("RGB")
                        w, h = rgb.size
                        red_bytes = rgb.getchannel("R").tobytes()
                        loaded_by_file[rel_path] = (w, h, red_bytes)
                grids[prop_id] = loaded_by_file[rel_path]
        return cls(grids)

    def _get(self, prop_id: str, x: int, y: int) -> int:
        w, h, data = self._grids[prop_id]
        cx = max(0, min(w - 1, x))
        cy = max(0, min(h - 1, y))
        return data[cy * w + cx]

    def sample(
        self,
        lat: int,
        lon: int,
        locales: dict[int, str] | None = None,
    ) -> dict[str, Any]:
        """Sample all planetary overlay values at integer (lat, lon) degrees."""
        lat_m = lat * 60
        lon_m = lon * 60
        # Exact formulas from PlanetUI.lua:GetOverlaysValue
        y = ((lat_m + 90 * 60) * 255) // (180 * 60)
        x = ((lon_m + 180 * 60) * 511) // (360 * 60)

        alt_raw = self._get("Altitude", x, y)
        temp_raw = self._get("Temperature", x, y)
        metals_raw = self._get("Metals", x, y)
        concrete_raw = self._get("Concrete", x, y)
        water_raw = self._get("Water", x, y)
        dust_devils_raw = self._get("DustDevils", x, y)
        dust_storm_raw = self._get("DustStorm", x, y)
        meteor_raw = self._get("Meteor", x, y)
        cold_wave_raw = 255 - temp_raw
        locale_id = self._get("Locales", x, y)
        terrain_type_raw = self._get("TerrainType", x, y)

        altitude_m = map_altitude_value(alt_raw)
        temperature_c = map_temperature_value(temp_raw)
        locale_name = locales.get(locale_id, "Colony Site") if locales else None

        return {
            "id": format_coord_id(lat, lon),
            "lat": lat,
            "lon": lon,
            "altitude_m": altitude_m,
            "altitude_raw": alt_raw,
            "temperature_c": temperature_c,
            "locale_id": locale_id,
            "locale_name": locale_name,
            "terrain_type_raw": terrain_type_raw,
            "resources": {
                "metals": {"raw": metals_raw, "rating": calc_value_in_quarters(metals_raw)},
                "concrete": {"raw": concrete_raw, "rating": calc_value_in_quarters(concrete_raw)},
                "water": {"raw": water_raw, "rating": calc_value_in_quarters(water_raw)},
            },
            "threats": {
                "dust_devils": {
                    "raw": dust_devils_raw,
                    "rating": calc_value_in_quarters(dust_devils_raw),
                },
                "dust_storms": {
                    "raw": dust_storm_raw,
                    "rating": calc_value_in_quarters(dust_storm_raw),
                },
                "meteors": {"raw": meteor_raw, "rating": calc_value_in_quarters(meteor_raw)},
                "cold_waves": {
                    "raw": cold_wave_raw,
                    "rating": calc_value_in_quarters(cold_wave_raw),
                },
            },
        }
