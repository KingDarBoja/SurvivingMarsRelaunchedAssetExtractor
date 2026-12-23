"""Merge runtime JSON dumps from the optional in-game Lua companion dumper."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from smr_extractor.core.json_writer import write_json, write_ndjson


def merge_lua_dump(dump_dir: Path, output_dir: Path) -> dict[str, Any]:
    """Merge runtime_map_coordinates.json and runtime_presets.json into extracted outputs."""
    if not dump_dir.is_dir():
        raise FileNotFoundError(f"Lua dump directory not found: {dump_dir}")
    if not output_dir.is_dir():
        raise FileNotFoundError(f"Extractor output directory not found: {output_dir}")

    stats: dict[str, Any] = {
        "dump_dir": str(dump_dir),
        "merged_at": datetime.now(timezone.utc).isoformat(),
        "coordinates_matched": 0,
        "coordinates_unmatched": 0,
        "presets_copied": False,
    }

    runtime_coords_path = dump_dir / "runtime_map_coordinates.json"
    if runtime_coords_path.is_file():
        runtime_data = json.loads(runtime_coords_path.read_text(encoding="utf-8"))
        runtime_list = (
            runtime_data.get("coordinates", runtime_data)
            if isinstance(runtime_data, dict)
            else runtime_data
        )
        by_id: dict[str, dict[str, Any]] = {}
        if isinstance(runtime_list, list):
            for entry in runtime_list:
                if isinstance(entry, dict) and isinstance(entry.get("id"), str):
                    by_id[entry["id"]] = entry

        json_path = output_dir / "map_coordinates.json"
        ndjson_path = output_dir / "map_coordinates.ndjson"
        matched = 0
        unmatched = 0

        if json_path.is_file():
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            coords = payload.get("coordinates", [])
            for rec in coords:
                hit = by_id.get(rec.get("id", ""))
                if hit is not None:
                    rec["runtime_blank_map"] = hit.get("blank_map")
                    rec["runtime_breakthroughs"] = hit.get("breakthroughs")
                    if "seed" in hit:
                        rec["runtime_seed"] = hit["seed"]
                    matched += 1
                else:
                    unmatched += 1
            write_json(json_path, payload, compact=True)
        elif ndjson_path.is_file():
            updated_rows: list[dict[str, Any]] = []
            with ndjson_path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    rec = json.loads(line)
                    hit = by_id.get(rec.get("id", ""))
                    if hit is not None:
                        rec["runtime_blank_map"] = hit.get("blank_map")
                        rec["runtime_breakthroughs"] = hit.get("breakthroughs")
                        if "seed" in hit:
                            rec["runtime_seed"] = hit["seed"]
                        matched += 1
                    else:
                        unmatched += 1
                    updated_rows.append(rec)
            write_ndjson(ndjson_path, updated_rows)

        stats["coordinates_matched"] = matched
        stats["coordinates_unmatched"] = unmatched

    runtime_presets_path = dump_dir / "runtime_presets.json"
    if runtime_presets_path.is_file():
        dst = output_dir / "runtime_presets.json"
        dst.write_bytes(runtime_presets_path.read_bytes())
        stats["presets_copied"] = True

    manifest_path = output_dir / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["lua_dump_merged"] = True
        manifest["lua_dump_stats"] = stats
        write_json(manifest_path, manifest, indent=2, compact=bool(manifest.get("options", {}).get("compact", False)))

    return stats
