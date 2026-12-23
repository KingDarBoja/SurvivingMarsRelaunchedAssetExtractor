"""Colonist traits and status effect presets extractor."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class TraitsExtractor(BaseExtractor):
    name = "traits"
    filename = "traits.json"
    description = "Colonist traits, quirks, flaws, specializations, and status effects"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        traits: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("TraitPreset"):
            entry: dict[str, Any] = {
                k: ctx.serialize(v) for k, v in item.node.fields.items()
            }
            if item.node.children:
                entry["effects"] = [ctx.serialize(c) for c in item.node.children]
            entry["source_dlc"] = item.source_dlc
            traits.append(entry)
        traits.sort(key=lambda x: (str(x.get("group") or ""), str(x.get("id") or "")))

        status_effects: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("StatusEffectPreset"):
            status_effects.append(
                {
                    **{k: ctx.serialize(v) for k, v in item.node.fields.items()},
                    "source_dlc": item.source_dlc,
                }
            )
        status_effects.sort(key=lambda x: str(x.get("id") or ""))

        return {
            "schema_version": SCHEMA_VERSION,
            "traits": traits,
            "status_effects": status_effects,
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return len(payload.get("traits", []))
