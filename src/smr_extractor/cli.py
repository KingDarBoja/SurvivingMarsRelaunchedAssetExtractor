"""Command-line interface for the Surviving Mars: Relaunched Asset Extractor."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any, Sequence

from smr_extractor import __version__
from smr_extractor.config import DEFAULT_GAME_DIR, DLC_NAMES, ExtractorConfig
from smr_extractor.core.flpk import FLPKArchive
from smr_extractor.core.icon_extractor import collect_referenced_icons, extract_referenced_icons
from smr_extractor.core.json_writer import write_json, write_manifest, write_ndjson
from smr_extractor.extractors import ALL_EXTRACTORS, select_extractors
from smr_extractor.extractors.base import ExtractionContext
from smr_extractor.extractors.map_coordinates import MapCoordinatesExtractor
from smr_extractor.merge_dump import merge_lua_dump

_KNOWN_SUBCOMMANDS = frozenset({"extract", "list-categories", "inspect-fpk", "merge-dump"})


def _add_extract_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--game-dir",
        type=Path,
        default=DEFAULT_GAME_DIR,
        help=f"Path to Surviving Mars: Relaunched (default: {DEFAULT_GAME_DIR})",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("output"),
        help="Output directory for extracted JSON files (default: ./output)",
    )
    parser.add_argument(
        "--categories",
        type=str,
        default="all",
        help="Comma-separated categories to extract, or 'all' (default: all)",
    )
    parser.add_argument(
        "--lang",
        type=str,
        default="English",
        help="Localization language pack in Local/<Lang>.fpk (default: English)",
    )
    parser.add_argument(
        "--dlc",
        type=str,
        default="all",
        help="'all', 'base', or comma-separated list e.g. 'base,alan,norman' (default: all)",
    )
    parser.add_argument(
        "--text-mode",
        choices=("clean", "both", "raw"),
        default="clean",
        help="Text localization formatting mode (default: clean)",
    )
    parser.add_argument(
        "--coord-step",
        type=int,
        default=1,
        help="Degree step for Mars coordinate grid (default: 1 = 50,901 points)",
    )
    parser.add_argument(
        "--coord-format",
        choices=("json", "ndjson"),
        default="json",
        help="Output format for map_coordinates (default: compact json)",
    )
    parser.add_argument(
        "--skip-coordinates",
        action="store_true",
        help="Skip full Mars coordinate grid extraction for faster runs",
    )
    parser.add_argument(
        "--include-obsolete",
        action="store_true",
        help="Include obsolete pre-Relaunched TechPreset.lua and legacy tech fields",
    )
    parser.add_argument(
        "--extract-icons",
        action="store_true",
        help="Extract referenced UI/DLC icons as PNG files into <out>/icons/",
    )
    parser.add_argument(
        "--indent",
        type=int,
        default=2,
        help="Indentation for pretty-printed JSON categories (default: 2)",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Minify all JSON output files (map_coordinates.json is compact by default)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="smr-extract",
        description="Standalone asset extractor for Surviving Mars: Relaunched (Project Spark).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_extract = sub.add_parser("extract", help="Extract game asset categories to JSON")
    _add_extract_args(p_extract)

    sub.add_parser("list-categories", help="List all available extraction categories")

    p_inspect = sub.add_parser("inspect-fpk", help="List entries inside an FLPK v1 .fpk archive")
    p_inspect.add_argument("fpk_path", type=Path, help="Path to the .fpk archive")
    p_inspect.add_argument("--filter", type=str, default="", help="Substring filter on entry path")
    p_inspect.add_argument("--limit", type=int, default=50, help="Maximum entries to display")

    p_merge = sub.add_parser(
        "merge-dump",
        help="Merge optional in-game Lua companion dump into extracted JSON outputs",
    )
    p_merge.add_argument("dump_dir", type=Path, help="Path to AppData/SMR_AssetDump directory")
    p_merge.add_argument(
        "--out",
        type=Path,
        default=Path("output"),
        help="Extracted JSON output directory to enrich (default: ./output)",
    )

    return parser


def run_extract(args: argparse.Namespace) -> int:
    t0 = time.perf_counter()
    dlc_raw = [d.strip() for d in args.dlc.split(",") if d.strip()]
    dlcs = None if any(d.lower() == "all" for d in dlc_raw) else dlc_raw
    categories = [c.strip() for c in args.categories.split(",") if c.strip()]

    config = ExtractorConfig(
        game_dir=args.game_dir,
        output_dir=args.out,
        language=args.lang,
        dlcs=dlcs,
        categories=categories,
        text_mode=args.text_mode,
        coord_step=args.coord_step,
        coord_format=args.coord_format,
        skip_coordinates=args.skip_coordinates,
        include_obsolete=args.include_obsolete,
        extract_icons=args.extract_icons,
        compact=args.compact,
        indent=args.indent,
    )
    config.validate_game_dir()
    config.output_dir.mkdir(parents=True, exist_ok=True)

    extractors = select_extractors(
        config.categories, skip_coordinates=config.skip_coordinates
    )
    active_dlcs = config.active_dlcs()
    dlc_label = ", ".join(f"{d} ({DLC_NAMES.get(d, d)})" for d in active_dlcs) or "none"
    print(f"Game dir : {config.game_dir}")
    print(f"Language : {config.language}")
    print(f"DLCs     : {dlc_label}")
    print(f"Output   : {config.output_dir.resolve()}")
    print(f"Running  : {len(extractors)} categories\n")

    ctx = ExtractionContext(config)
    print(f"Loaded localization: {len(ctx.loc):,} strings from {ctx.loc.source_path}")

    category_stats: dict[str, dict[str, Any]] = {}
    referenced_icons: set[str] = set()

    for ext in extractors:
        et0 = time.perf_counter()
        if isinstance(ext, MapCoordinatesExtractor) and config.coord_format == "ndjson":
            out_path = config.output_dir / "map_coordinates.ndjson"
            count = 0

            def _counting_iter():
                nonlocal count
                for rec in ext.iter_coordinates(ctx):
                    count += 1
                    yield rec

            size_bytes = write_ndjson(out_path, _counting_iter())
            category_stats[ext.name] = {
                "file": out_path.name,
                "record_count": count,
                "size_bytes": size_bytes,
                "compact": True,
                "format": "ndjson",
            }
        else:
            payload = ext.extract(ctx)
            if config.extract_icons and ext.name != "map_coordinates":
                referenced_icons.update(collect_referenced_icons(payload))
            out_path = config.output_dir / ext.filename
            use_compact = config.compact or ext.compact_default
            size_bytes = write_json(
                out_path, payload, indent=config.indent, compact=use_compact
            )
            count = ext.record_count(payload)
            category_stats[ext.name] = {
                "file": out_path.name,
                "record_count": count,
                "size_bytes": size_bytes,
                "compact": use_compact,
                "format": "json",
            }

        dt = time.perf_counter() - et0
        sz_kb = category_stats[ext.name]["size_bytes"] / 1024
        print(
            f"  [OK] {category_stats[ext.name]['file']:<28} "
            f"{category_stats[ext.name]['record_count']:>6,} records  "
            f"{sz_kb:>9.1f} KB  ({dt:.2f}s)"
        )

    icon_stats: dict[str, Any] | None = None
    if config.extract_icons:
        it0 = time.perf_counter()
        print(f"\nExtracting {len(referenced_icons):,} referenced icons...")
        icon_stats = extract_referenced_icons(config, referenced_icons)
        idt = time.perf_counter() - it0
        print(
            f"  [OK] PNG: {icon_stats['extracted_png']:,}  "
            f"DDS fallback: {icon_stats['extracted_dds_fallback']:,}  "
            f"Missing: {icon_stats['missing_count']:,}  ({idt:.2f}s)"
        )

    manifest_path = write_manifest(
        config.output_dir, config, category_stats, icon_stats=icon_stats
    )
    total_dt = time.perf_counter() - t0
    print(f"\nDone in {total_dt:.2f}s. Manifest: {manifest_path}")
    return 0


def run_list_categories() -> int:
    print(f"{'Category':<26} {'Output File':<28} Description")
    print("-" * 96)
    for ext in ALL_EXTRACTORS:
        suffix = " (compact default)" if ext.compact_default else ""
        print(f"{ext.name:<26} {ext.filename:<28} {ext.description}{suffix}")
    return 0


def run_inspect_fpk(args: argparse.Namespace) -> int:
    with FLPKArchive(args.fpk_path) as arc:
        entries = arc.list_entries()
        if args.filter:
            needle = args.filter.lower()
            entries = [e for e in entries if needle in e.path.lower()]
        print(f"Archive: {args.fpk_path}  (version={arc.version}, total_files={len(arc)}, matched={len(entries)})")
        for entry in entries[: args.limit]:
            kind = "ZSTD" if entry.is_compressed else "RAW "
            print(f"  [{kind}] {entry.size:>10,}  @{entry.offset:<12} {entry.path}")
        if len(entries) > args.limit:
            print(f"  ... ({len(entries) - args.limit} more entries omitted)")
    return 0


def run_merge_dump(args: argparse.Namespace) -> int:
    stats = merge_lua_dump(args.dump_dir, args.out)
    print(
        f"Merged Lua dump from {stats['dump_dir']} into {args.out}: "
        f"matched={stats['coordinates_matched']:,}, "
        f"unmatched={stats['coordinates_unmatched']:,}, "
        f"presets_copied={stats['presets_copied']}"
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    # Allow calling `smr-extract --game-dir ...` directly without typing `extract`
    if not raw_argv or (
        raw_argv[0] not in _KNOWN_SUBCOMMANDS
        and raw_argv[0] not in ("-h", "--help", "--version")
    ):
        raw_argv = ["extract", *raw_argv]

    parser = build_parser()
    args = parser.parse_args(raw_argv)

    if args.command == "list-categories":
        return run_list_categories()
    if args.command == "inspect-fpk":
        return run_inspect_fpk(args)
    if args.command == "merge-dump":
        return run_merge_dump(args)
    return run_extract(args)


if __name__ == "__main__":
    raise SystemExit(main())
