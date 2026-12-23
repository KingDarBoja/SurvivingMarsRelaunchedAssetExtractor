"""Mission sponsors, sponsor goals, mission logos, and rival colony AI extractors."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCALE_MIL, SCHEMA_VERSION, scale_number
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class SponsorsExtractor(BaseExtractor):
    name = "sponsors"
    filename = "sponsors.json"
    description = "Mission sponsors, sponsor goals, logos, and rival colony AI presets"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        sponsors: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("MissionSponsorPreset"):
            f = item.node.fields
            entry: dict[str, Any] = {
                "id": f.get("id"),
                "display_name": ctx.resolve_text(f.get("display_name")),
                "effect": ctx.resolve_text(f.get("effect")),
                "flavor_text": ctx.resolve_text(f.get("flavor_text")),
                "difficulty": ctx.resolve_text(f.get("difficulty")),
                "recommendation": ctx.resolve_text(f.get("Recommendation")),
                "group": f.get("group"),
                "hidden": bool(f.get("hidden", False)),
                "sort_key": f.get("SortKey"),
                "challenge_mod": f.get("challenge_mod"),
                "funding_millions": f.get("funding"),
                "cargo_kg": f.get("cargo"),
                "initial_rockets": f.get("initial_rockets"),
                "initial_applicants": f.get("initial_applicants"),
                "research_points": f.get("research_points"),
                "default_logo": f.get("default_logo"),
                "faction": f.get("faction"),
                "default_founding_faction": f.get("DefaultFoundingFaction"),
                "black_market_resource": f.get("black_market_resource"),
                "black_market_price_millions": scale_number(
                    f.get("black_market_price"), SCALE_MIL
                ),
                "planetary_events_fee_millions": scale_number(
                    f.get("planetary_events_fee"), SCALE_MIL
                ),
                "goals": [
                    f[f"sponsor_goal_{i}"] for i in range(1, 6) if f.get(f"sponsor_goal_{i}")
                ],
                "effects": [ctx.serialize(c) for c in item.node.children],
                "source_dlc": item.source_dlc,
            }
            sponsors.append(entry)
        sponsors.sort(key=lambda x: (x.get("sort_key") or 0, str(x.get("id") or "")))

        goals: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("SponsorGoals"):
            f = item.node.fields
            goals.append(
                {
                    **{k: ctx.serialize(v) for k, v in f.items()},
                    "source_dlc": item.source_dlc,
                }
            )
        goals.sort(key=lambda x: str(x.get("id") or ""))

        logos: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("MissionLogoPreset"):
            f = item.node.fields
            logos.append(
                {
                    "id": f.get("id"),
                    "display_name": ctx.resolve_text(f.get("display_name")),
                    "image": f.get("image"),
                    "entity_name": f.get("entity_name"),
                    "group": f.get("group"),
                    "source_dlc": item.source_dlc,
                }
            )
        logos.sort(key=lambda x: str(x.get("id") or ""))

        rivals: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("DumbAIDef"):
            f = item.node.fields
            rivals.append(
                {
                    **{k: ctx.serialize(v) for k, v in f.items()},
                    "source_dlc": item.source_dlc,
                }
            )
        rivals.sort(key=lambda x: str(x.get("id") or ""))

        return {
            "schema_version": SCHEMA_VERSION,
            "sponsors": sponsors,
            "sponsor_goals": goals,
            "logos": logos,
            "rival_colonies": rivals,
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return len(payload.get("sponsors", []))
