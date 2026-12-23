"""Curated and challenge landing spots enriched with sampled Mars overlay values."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class LandingSpotsExtractor(BaseExtractor):
    name = "landing_spots"
    filename = "landing_spots.json"
    description = "Curated and challenge landing spots enriched with Mars overlay ratings"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        sampler = ctx.get_overlay_sampler()
        locales = ctx.get_mars_locales()

        challenge_ids = {
            item.node.fields.get("id")
            for item in ctx.get_merged_presets("Challenge")
            if isinstance(item.node.fields.get("id"), str)
        }

        spots: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("LandingSpot"):
            f = item.node.fields
            sid = f.get("id")
            lat = int(f.get("latitude", 0))
            lon = int(f.get("longitude", 0))
            sampled = sampler.sample(lat, lon, locales=locales)
            spots.append(
                {
                    "id": sid,
                    "group": f.get("group"),
                    "display_name": ctx.resolve_text(f.get("display_name")),
                    "quickstart": bool(f.get("quickstart", False)),
                    "map": f.get("map") or None,
                    "challenge_id": sid if (f.get("group") == "Challenges" or sid in challenge_ids) else None,
                    "coord_id": sampled["id"],
                    "lat": lat,
                    "lon": lon,
                    "altitude_m": sampled["altitude_m"],
                    "temperature_c": sampled["temperature_c"],
                    "locale_id": sampled["locale_id"],
                    "locale_name": sampled["locale_name"],
                    "resources": sampled["resources"],
                    "threats": sampled["threats"],
                    "source_dlc": item.source_dlc,
                }
            )

        spots.sort(key=lambda x: (str(x.get("group") or ""), str(x.get("id") or "")))
        return {
            "schema_version": SCHEMA_VERSION,
            "landing_spots": spots,
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return len(payload.get("landing_spots", []))
