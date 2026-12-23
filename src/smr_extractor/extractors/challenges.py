"""Challenges extractor cross-referenced with LandingSpot coordinates."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class ChallengesExtractor(BaseExtractor):
    name = "challenges"
    filename = "challenges.json"
    description = "Challenge scenarios cross-referenced with Mars landing coordinates"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        spots_by_id: dict[str, tuple[int, int]] = {}
        for item in ctx.get_merged_presets("LandingSpot"):
            f = item.node.fields
            sid = f.get("id")
            if isinstance(sid, str):
                spots_by_id[sid] = (int(f.get("latitude", 0)), int(f.get("longitude", 0)))

        challenges: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("Challenge"):
            entry: dict[str, Any] = {
                k: ctx.serialize(v) for k, v in item.node.fields.items()
            }
            cid = entry.get("id")
            if isinstance(cid, str) and cid in spots_by_id:
                lat, lon = spots_by_id[cid]
                entry["latitude"] = lat
                entry["longitude"] = lon
            entry["source_dlc"] = item.source_dlc
            challenges.append(entry)
        challenges.sort(key=lambda x: str(x.get("id") or ""))
        return {"schema_version": SCHEMA_VERSION, "challenges": challenges}
