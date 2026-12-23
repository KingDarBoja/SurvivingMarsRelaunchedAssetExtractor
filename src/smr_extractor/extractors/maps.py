"""Maps extractor decoding all 144 MapData bytecode chunks plus RandomMapPresets."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.core.overlay import map_challenge_rating_to_difficulty
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class MapsExtractor(BaseExtractor):
    name = "maps"
    filename = "maps.json"
    description = "Decoded MapData definitions from Packs/Data.fpk and RandomMapPresets"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        raw_maps = ctx.get_map_data()
        maps_out: list[dict[str, Any]] = []
        for map_id, data in sorted(raw_maps.items()):
            rating = data.get("challenge_rating")
            entry: dict[str, Any] = {
                "id": map_id,
                "internal_id": data.get("id"),
                "group": data.get("group"),
                "is_random_map": bool(data.get("IsRandomMap", False)),
                "is_prefab_map": bool(data.get("IsPrefabMap", False)),
                "environment": data.get("Environment"),
                "weight": data.get("weight", 100),
                "challenge_rating": rating,
                "topography_difficulty": (
                    map_challenge_rating_to_difficulty(rating)
                    if isinstance(rating, int)
                    else None
                ),
                "map_altitude": data.get("map_altitude"),
                "map_latitude": data.get("map_latitude"),
                "map_longitude": data.get("map_longitude"),
                "map_location": data.get("map_location"),
                "map_location_exclude": bool(data.get("map_location_exclude", False)),
                "map_location_exclusive": bool(data.get("map_location_exclusive", False)),
                "type_info": data.get("type_info"),
                "width": data.get("Width"),
                "height": data.get("Height"),
                "height_map_avg": data.get("HeightMapAvg"),
                "height_map_min": data.get("HeightMapMin"),
                "height_map_max": data.get("HeightMapMax"),
                "base_layer": data.get("BaseLayer"),
                "lightmodel": data.get("Lightmodel"),
                "map_settings": {
                    k.removeprefix("MapSettings_"): v
                    for k, v in data.items()
                    if k.startswith("MapSettings_")
                },
            }
            maps_out.append(entry)

        random_presets: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("RandomMapPreset"):
            f = item.node.fields
            random_presets.append(
                {
                    **{k: ctx.serialize(v) for k, v in f.items()},
                    "source_dlc": item.source_dlc,
                }
            )
        random_presets.sort(key=lambda x: str(x.get("Id") or x.get("id") or ""))

        return {
            "schema_version": SCHEMA_VERSION,
            "maps": maps_out,
            "random_map_presets": random_presets,
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return len(payload.get("maps", []))
