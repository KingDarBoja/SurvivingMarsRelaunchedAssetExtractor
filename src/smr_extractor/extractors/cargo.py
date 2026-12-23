"""Rocket cargo prefabs, resources, units, and resupply presets extractor."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCALE_MIL, SCHEMA_VERSION, scale_number
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class CargoExtractor(BaseExtractor):
    name = "cargo"
    filename = "cargo.json"
    description = "Rocket cargo prefabs, resource packs, units, and resupply presets"

    def _dump(self, ctx: ExtractionContext, class_name: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets(class_name):
            entry: dict[str, Any] = {
                k: ctx.serialize(v) for k, v in item.node.fields.items()
            }
            if isinstance(entry.get("price"), (int, float)):
                # Cargo prices are stored in raw dollars (e.g. 30_000_000 = 30M)
                entry["price"] = scale_number(entry["price"], SCALE_MIL)
            entry["source_dlc"] = item.source_dlc
            out.append(entry)
        out.sort(key=lambda x: (str(x.get("group") or ""), str(x.get("id") or "")))
        return out

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "prefabs": self._dump(ctx, "CargoBuildingPrefab"),
            "resources": self._dump(ctx, "CargoResource"),
            "units": self._dump(ctx, "CargoUnit"),
            "other_cargo": self._dump(ctx, "Cargo"),
            "resupply_presets": self._dump(ctx, "ResupplyPreset"),
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return (
            len(payload.get("prefabs", []))
            + len(payload.get("resources", []))
            + len(payload.get("units", []))
            + len(payload.get("other_cargo", []))
        )
