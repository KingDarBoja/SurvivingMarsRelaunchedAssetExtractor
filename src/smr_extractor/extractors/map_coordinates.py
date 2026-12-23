"""Full Mars planetary coordinate grid extractor (compact JSON by default)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterator

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.core.overlay import overlay_altitude_value
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


def _in_range(val: int, rng: dict[str, Any] | None) -> bool:
    if not isinstance(rng, dict):
        return True
    lo = rng.get("from")
    hi = rng.get("to")
    if isinstance(lo, (int, float)) and val < lo:
        return False
    if isinstance(hi, (int, float)) and val > hi:
        return False
    return True


def _prepare_random_maps(map_data: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for map_id, d in sorted(map_data.items()):
        if not d.get("IsRandomMap") or d.get("map_location_exclude"):
            continue
        loc_list = d.get("map_location")
        if isinstance(loc_list, list):
            locations = set(str(x) for x in loc_list)
        elif isinstance(loc_list, dict):
            locations = {str(v) for v in loc_list.values()}
        else:
            locations = set()
        candidates.append(
            {
                "id": map_id,
                "alt": d.get("map_altitude"),
                "lat": d.get("map_latitude"),
                "lon": d.get("map_longitude"),
                "locations": locations,
                "exclusive": bool(d.get("map_location_exclusive", False)),
            }
        )
    return candidates


def _eligible_blank_maps(
    candidates: list[dict[str, Any]],
    alt_overlay: int,
    lat: int,
    lon: int,
    locale_name: str | None,
) -> list[str]:
    """Port of PreGameMenus.lua:GetRandomMapName eligibility filtering."""
    matched: list[str] = []
    exclusive_mode = False
    for c in candidates:
        locs = c["locations"]
        if locs and (locale_name is None or locale_name not in locs):
            continue
        if exclusive_mode and not c["exclusive"]:
            continue
        if (
            _in_range(alt_overlay, c["alt"])
            and _in_range(lat, c["lat"])
            and _in_range(lon, c["lon"])
        ):
            if c["exclusive"] and not exclusive_mode:
                matched = []
                exclusive_mode = True
            matched.append(c["id"])
    return matched


class MapCoordinatesExtractor(BaseExtractor):
    name = "map_coordinates"
    filename = "map_coordinates.json"
    description = "Full Mars landing coordinate grid with overlay ratings and eligible maps"
    compact_default = True  # Confirmed user decision #1

    def iter_coordinates(self, ctx: ExtractionContext) -> Iterator[dict[str, Any]]:
        """Yield coordinate records for -70..70 lat x -180..180 lon at coord_step."""
        step = ctx.config.coord_step
        sampler = ctx.get_overlay_sampler()
        locales = ctx.get_mars_locales()
        candidates = _prepare_random_maps(ctx.get_map_data())

        spots_by_coord: dict[tuple[int, int], list[str]] = defaultdict(list)
        for item in ctx.get_merged_presets("LandingSpot"):
            f = item.node.fields
            sid = f.get("id")
            if isinstance(sid, str):
                spots_by_coord[(int(f.get("latitude", 0)), int(f.get("longitude", 0)))].append(sid)

        for lat in range(-70, 71, step):
            for lon in range(-180, 181, step):
                rec = sampler.sample(lat, lon, locales=locales)
                alt_overlay = overlay_altitude_value(rec["altitude_m"])
                rec.pop("altitude_raw", None)
                rec["landing_spots"] = sorted(spots_by_coord.get((lat, lon), []))
                rec["eligible_blank_maps"] = _eligible_blank_maps(
                    candidates, alt_overlay, lat, lon, rec["locale_name"]
                )
                rec["runtime_blank_map"] = None
                rec["runtime_breakthroughs"] = None
                yield rec

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        coords = list(self.iter_coordinates(ctx))
        return {
            "schema_version": SCHEMA_VERSION,
            "step_degrees": ctx.config.coord_step,
            "total_coordinates": len(coords),
            "coordinates": coords,
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return int(payload.get("total_coordinates", len(payload.get("coordinates", []))))
