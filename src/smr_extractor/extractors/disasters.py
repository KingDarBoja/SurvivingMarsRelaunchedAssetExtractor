"""Disaster MapSettings presets extractor."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext

_DISASTER_CLASSES: tuple[tuple[str, str], ...] = (
    ("cold_waves", "MapSettings_ColdWave"),
    ("dust_devils", "MapSettings_DustDevils"),
    ("dust_storms", "MapSettings_DustStorm"),
    ("meteors", "MapSettings_Meteor"),
    ("marsquakes", "MapSettings_Marsquake"),
    ("rains", "MapSettings_RainsDisaster"),
    ("underground_marsquakes", "MapSettings_UndergroundMarsquake"),
)


class DisastersExtractor(BaseExtractor):
    name = "disasters"
    filename = "disasters.json"
    description = "Disaster MapSettings across Cold Waves, Dust Devils/Storms, Meteors, Quakes, Rains"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        payload: dict[str, Any] = {"schema_version": SCHEMA_VERSION}
        for key, cls_name in _DISASTER_CLASSES:
            rows: list[dict[str, Any]] = []
            for item in ctx.get_merged_presets(cls_name):
                rows.append(
                    {
                        **{k: ctx.serialize(v) for k, v in item.node.fields.items()},
                        "source_dlc": item.source_dlc,
                    }
                )
            rows.sort(key=lambda x: (x.get("strength") or 0, str(x.get("id") or "")))
            payload[key] = rows
        return payload

    def record_count(self, payload: dict[str, Any]) -> int:
        return sum(len(v) for k, v in payload.items() if k != "schema_version" and isinstance(v, list))
