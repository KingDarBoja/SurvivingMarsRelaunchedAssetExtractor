"""Achievements extractor."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class AchievementsExtractor(BaseExtractor):
    name = "achievements"
    filename = "achievements.json"
    description = "Game achievements with descriptions, unlock instructions, and platform IDs"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        achievements: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("Achievement"):
            f = item.node.fields
            achievements.append(
                {
                    "id": f.get("id"),
                    "group": f.get("group"),
                    "display_name": ctx.resolve_text(f.get("display_name")),
                    "description": ctx.resolve_text(f.get("description")),
                    "how_to": ctx.resolve_text(f.get("how_to")),
                    "image": f.get("image"),
                    "steam_id": f.get("steam_id"),
                    "xbox_id": f.get("xbox_id"),
                    "ps5_id": f.get("ps5_id"),
                    "epic": bool(f.get("epic", False)),
                    "source_dlc": item.source_dlc,
                }
            )
        achievements.sort(key=lambda x: (str(x.get("group") or ""), str(x.get("id") or "")))
        return {"schema_version": SCHEMA_VERSION, "achievements": achievements}
