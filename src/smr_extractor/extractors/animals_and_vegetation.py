"""Animals and terraforming vegetation presets extractor."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class AnimalsAndVegetationExtractor(BaseExtractor):
    name = "animals_and_vegetation"
    filename = "animals_and_vegetation.json"
    description = "Ranch animals, pets, wildlife, and terraforming vegetation species"

    def _dump(self, ctx: ExtractionContext, class_name: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets(class_name):
            out.append(
                {
                    **{k: ctx.serialize(v) for k, v in item.node.fields.items()},
                    "source_dlc": item.source_dlc,
                }
            )
        out.sort(key=lambda x: (str(x.get("group") or ""), str(x.get("id") or "")))
        return out

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "animals": self._dump(ctx, "Animal"),
            "vegetation": self._dump(ctx, "Vegetation"),
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return len(payload.get("animals", [])) + len(payload.get("vegetation", []))
