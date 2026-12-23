"""Political factions and faction polarization presets extractor."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext, int_to_rgba


class FactionsExtractor(BaseExtractor):
    name = "factions"
    filename = "factions.json"
    description = "Martian and sponsor factions with likes, dislikes, and polarization rules"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        factions: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("FactionDef"):
            f = item.node.fields
            entry: dict[str, Any] = {
                "id": f.get("id"),
                "display_name": ctx.resolve_text(f.get("display_name")),
                "flavor_text": ctx.resolve_text(f.get("flavor_text")),
                "approves": ctx.resolve_text(f.get("approves")),
                "disapproves": ctx.resolve_text(f.get("disapproves")),
                "group": f.get("group"),
                "icon": f.get("icon"),
                "color": int_to_rgba(f.get("Color")),
                "second_color": int_to_rgba(f.get("SecondColor")),
                "is_martian": bool(f.get("is_martian", False)),
                "is_sponsor": bool(f.get("is_sponsor", False)),
                "disaster_type": f.get("DisasterType"),
                "hated_factions": ctx.serialize(f.get("hated_factions", [])),
                "likes": ctx.serialize(f.get("likes", [])),
                "dislikes": ctx.serialize(f.get("dislikes", [])),
                "source_dlc": item.source_dlc,
            }
            factions.append(entry)
        factions.sort(key=lambda x: (str(x.get("group") or ""), str(x.get("id") or "")))

        polarizations: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("FactionPolarizationDef"):
            polarizations.append(
                {
                    **{k: ctx.serialize(v) for k, v in item.node.fields.items()},
                    "source_dlc": item.source_dlc,
                }
            )
        polarizations.sort(key=lambda x: str(x.get("id") or ""))

        return {
            "schema_version": SCHEMA_VERSION,
            "factions": factions,
            "polarizations": polarizations,
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return len(payload.get("factions", []))
