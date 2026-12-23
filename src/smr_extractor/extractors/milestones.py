"""Colony milestones extractor."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class MilestonesExtractor(BaseExtractor):
    name = "milestones"
    filename = "milestones.json"
    description = "Colony milestones, target conditions, and scoring rewards"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        milestones: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("Milestone"):
            milestones.append(
                {
                    **{k: ctx.serialize(v) for k, v in item.node.fields.items()},
                    "source_dlc": item.source_dlc,
                }
            )
        milestones.sort(key=lambda x: (x.get("SortKey") or 0, str(x.get("id") or "")))
        return {"schema_version": SCHEMA_VERSION, "milestones": milestones}
