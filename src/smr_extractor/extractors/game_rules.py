"""Game rules presets extractor."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class GameRulesExtractor(BaseExtractor):
    name = "game_rules"
    filename = "game_rules.json"
    description = "Optional mission game rules with challenge modifiers and effects"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        rules: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("GameRuleDef"):
            entry: dict[str, Any] = {
                k: ctx.serialize(v) for k, v in item.node.fields.items()
            }
            if item.node.children:
                entry["effects"] = [ctx.serialize(c) for c in item.node.children]
            entry["source_dlc"] = item.source_dlc
            rules.append(entry)
        rules.sort(key=lambda x: str(x.get("id") or ""))
        return {"schema_version": SCHEMA_VERSION, "game_rules": rules}
