"""JSON, NDJSON, and manifest.json output writers."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from smr_extractor.config import SCHEMA_VERSION, ExtractorConfig


def write_json(
    path: Path,
    data: Any,
    *,
    indent: int = 2,
    compact: bool = False,
) -> int:
    """Write UTF-8 JSON file and return file size in bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if compact:
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    else:
        payload = json.dumps(data, ensure_ascii=False, indent=indent) + "\n"
    encoded = payload.encode("utf-8")
    path.write_bytes(encoded)
    return len(encoded)


def write_ndjson(path: Path, records: Iterable[Any]) -> int:
    """Write newline-delimited compact JSON records and return file size in bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    with path.open("wb") as fh:
        for rec in records:
            line = (json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n").encode(
                "utf-8"
            )
            fh.write(line)
            total += len(line)
    return total


def write_manifest(
    output_dir: Path,
    config: ExtractorConfig,
    category_stats: dict[str, dict[str, Any]],
    *,
    icon_stats: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> Path:
    """Write manifest.json summarizing extraction metadata and generated outputs."""
    manifest: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "extracted_at": datetime.now(timezone.utc).isoformat(),
        "game_dir": str(config.game_dir),
        "language": config.language,
        "dlcs_detected": config.detect_dlcs(),
        "dlcs_included": config.active_dlcs(),
        "options": {
            "text_mode": config.text_mode,
            "coord_step": config.coord_step,
            "coord_format": config.coord_format,
            "skip_coordinates": config.skip_coordinates,
            "include_obsolete": config.include_obsolete,
            "extract_icons": config.extract_icons,
            "compact": config.compact,
            "scaled_values_only": True,
        },
        "categories": category_stats,
    }
    if icon_stats is not None:
        manifest["icons"] = icon_stats
    if extra:
        manifest.update(extra)

    out_path = output_dir / "manifest.json"
    write_json(out_path, manifest, indent=config.indent, compact=config.compact)
    return out_path
