"""Global DefineConst constants extractor."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class ConstantsExtractor(BaseExtractor):
    name = "constants"
    filename = "constants.json"
    description = "Global engine and gameplay DefineConst entries grouped by category"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        grouped: dict[str, dict[str, Any]] = {}
        total = 0
        for source_dlc, node in ctx.get_constants():
            f = node.fields
            group = str(f.get("group") or "Default")
            cid = f.get("id")
            if not isinstance(cid, str):
                continue
            entry: dict[str, Any] = {
                "value": ctx.serialize(f.get("value")),
                "source_dlc": source_dlc,
            }
            if "type" in f:
                entry["type"] = f["type"]
            if "scale" in f:
                entry["scale"] = f["scale"]
            if "help" in f:
                entry["help"] = ctx.resolve_text(f["help"])
            if "Comment" in f:
                entry["comment"] = f["Comment"]
            grouped.setdefault(group, {})[cid] = entry
            total += 1

        sorted_groups = {
            g: dict(sorted(vals.items())) for g, vals in sorted(grouped.items())
        }
        return {
            "schema_version": SCHEMA_VERSION,
            "total_constants": total,
            "groups": sorted_groups,
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return int(payload.get("total_constants", 0))
