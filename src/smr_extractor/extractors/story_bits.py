"""Story bits, story bit categories, popup events, and negotiations extractor."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class StoryBitsExtractor(BaseExtractor):
    name = "story_bits"
    filename = "story_bits.json"
    description = "Narrative StoryBits, categories, popup events, and faction negotiations"

    def _dump(self, ctx: ExtractionContext, class_name: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets(class_name):
            entry: dict[str, Any] = {
                k: ctx.serialize(v) for k, v in item.node.fields.items()
            }
            if item.node.children:
                entry["children"] = [ctx.serialize(c) for c in item.node.children]
            entry["source_dlc"] = item.source_dlc
            out.append(entry)
        out.sort(key=lambda x: (str(x.get("group") or ""), str(x.get("id") or "")))
        return out

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "story_bits": self._dump(ctx, "StoryBit"),
            "categories": self._dump(ctx, "StoryBitCategory"),
            "popup_events": self._dump(ctx, "PopupEvent"),
            "negotiations": self._dump(ctx, "Negotiation"),
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return len(payload.get("story_bits", []))
