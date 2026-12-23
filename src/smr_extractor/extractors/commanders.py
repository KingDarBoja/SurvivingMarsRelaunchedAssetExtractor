"""Commander profile presets extractor."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.core.lua_parser import PlaceObjNode
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class CommandersExtractor(BaseExtractor):
    name = "commanders"
    filename = "commanders.json"
    description = "Commander profiles, bonus techs, perks, and difficulty modifiers"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        commanders: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("CommanderProfilePreset"):
            f = item.node.fields
            bonus_techs = [
                c.fields.get("Research")
                for c in item.node.children
                if isinstance(c, PlaceObjNode)
                and c.class_name == "Effect_GrantTech"
                and isinstance(c.fields.get("Research"), str)
            ]
            entry: dict[str, Any] = {
                "id": f.get("id"),
                "display_name": ctx.resolve_text(f.get("display_name")),
                "effect": ctx.resolve_text(f.get("effect")),
                "recommendation": ctx.resolve_text(f.get("Recommendation")),
                "group": f.get("group"),
                "sort_key": f.get("SortKey"),
                "challenge_mod": f.get("challenge_mod", 0),
                "bonus_rockets": f.get("bonus_rockets"),
                "bonus_techs": bonus_techs,
                "effects": [ctx.serialize(c) for c in item.node.children],
                "source_dlc": item.source_dlc,
            }
            commanders.append(entry)
        commanders.sort(key=lambda x: (x.get("sort_key") or 0, str(x.get("id") or "")))
        return {"schema_version": SCHEMA_VERSION, "commanders": commanders}
