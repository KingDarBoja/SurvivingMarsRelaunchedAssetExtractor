"""Asteroids, asteroid traits, POIs, planetary anomalies, and discovery presets extractor."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class AsteroidsAndPOIsExtractor(BaseExtractor):
    name = "asteroids_and_pois"
    filename = "asteroids_and_pois.json"
    description = "Discovery asteroids, asteroid traits, POIs, planetary anomalies, and events"

    def _dump(self, ctx: ExtractionContext, class_name: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets(class_name):
            entry: dict[str, Any] = {
                k: ctx.serialize(v) for k, v in item.node.fields.items()
            }
            if item.node.children:
                entry["effects"] = [ctx.serialize(c) for c in item.node.children]
            entry["source_dlc"] = item.source_dlc
            out.append(entry)
        out.sort(key=lambda x: str(x.get("id") or ""))
        return out

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "asteroids": self._dump(ctx, "DiscoveryAsteroidPreset"),
            "asteroid_traits": self._dump(ctx, "AsteroidTraitPreset"),
            "pois": self._dump(ctx, "POI"),
            "planetary_anomalies": self._dump(ctx, "PlanetaryAnomalyDescription"),
            "discovery_events": self._dump(ctx, "DiscoveryEventPreset"),
            "discovery_generics": self._dump(ctx, "DiscoveryGenericPreset"),
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return sum(len(v) for k, v in payload.items() if k != "schema_version" and isinstance(v, list))
