"""In-game encyclopedia articles extractor."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class EncyclopediaExtractor(BaseExtractor):
    name = "encyclopedia"
    filename = "encyclopedia.json"
    description = "In-game encyclopedia articles grouped by topic"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        articles: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("EncyclopediaArticle"):
            f = item.node.fields
            articles.append(
                {
                    "id": f.get("id"),
                    "group": f.get("group"),
                    "title": ctx.resolve_text(f.get("title_text") or f.get("display_name")),
                    "text": ctx.resolve_text(f.get("text")),
                    "image": f.get("image"),
                    "sort_key": f.get("SortKey"),
                    "source_dlc": item.source_dlc,
                }
            )
        articles.sort(
            key=lambda x: (
                str(x.get("group") or ""),
                x.get("sort_key") or 0,
                str(x.get("id") or ""),
            )
        )
        return {"schema_version": SCHEMA_VERSION, "articles": articles}

    def record_count(self, payload: dict[str, Any]) -> int:
        return len(payload.get("articles", []))
