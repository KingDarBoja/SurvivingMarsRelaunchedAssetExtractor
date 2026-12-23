"""Laws, policies, assembly choices, independence progress, and flight policies."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class LawsAndPoliciesExtractor(BaseExtractor):
    name = "laws_and_policies"
    filename = "laws_and_policies.json"
    description = "Martian Assembly laws, policy defs/categories, independence, and flight policies"

    def _dump(self, ctx: ExtractionContext, class_name: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets(class_name):
            entry: dict[str, Any] = {
                k: ctx.serialize(v) for k, v in item.node.fields.items()
            }
            if item.node.children:
                entry["effects"] = [ctx.serialize(c) for c in item.node.children]
            entry["source_dlc"] = item.source_dlc
            out.append(entry)
        out.sort(key=lambda x: (str(x.get("group") or ""), str(x.get("id") or "")))
        return out

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "laws": self._dump(ctx, "LawDef"),
            "policies": self._dump(ctx, "PolicyDef"),
            "policy_categories": self._dump(ctx, "PolicyCategoryDef"),
            "assembly_choices": self._dump(ctx, "AssemblyChoiceDef"),
            "independence_progress": self._dump(ctx, "IndependenceProgressDef"),
            "flight_policies": self._dump(ctx, "FlightPolicyDef"),
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return len(payload.get("laws", []))
