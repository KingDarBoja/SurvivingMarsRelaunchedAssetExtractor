"""Base extractor interface, shared ExtractionContext, and JSON serialization helpers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from smr_extractor.config import ExtractorConfig, TextMode
from smr_extractor.core.flpk import FLPKArchive
from smr_extractor.core.localization import LocalizationTable, LocalizedText
from smr_extractor.core.lua_parser import (
    DefineConstNode,
    LuaBox,
    LuaColor,
    LuaExpr,
    LuaFunction,
    LuaPoint,
    LuaRange,
    LuaSet,
    PlaceObjNode,
    parse_lua_file,
    parse_lua_table_assignment,
)
from smr_extractor.core.luac_mapdata import decode_luac_mapdata
from smr_extractor.core.overlay import OverlaySampler


@dataclass(slots=True)
class TaggedPreset:
    """A parsed PlaceObjNode annotated with its originating DLC and file path."""

    node: PlaceObjNode
    source_dlc: str
    source_file: str


def serialize_value(
    val: Any,
    loc: LocalizationTable,
    *,
    params: dict[str, Any] | None = None,
    text_mode: TextMode = "clean",
    preset_names: dict[tuple[str, str], str] | None = None,
) -> Any:
    """Recursively convert parsed Lua AST/engine values into clean JSON-serializable objects."""
    if val is None or isinstance(val, (bool, int, float)):
        return val
    if isinstance(val, LocalizedText):
        return loc.resolve(val, params=params, text_mode=text_mode, preset_names=preset_names)
    if isinstance(val, str):
        return val
    if isinstance(val, LuaPoint):
        out: dict[str, Any] = {"x": val.x, "y": val.y}
        if val.z is not None:
            out["z"] = val.z
        return out
    if isinstance(val, LuaBox):
        return {
            "min_x": val.min_x,
            "min_y": val.min_y,
            "max_x": val.max_x,
            "max_y": val.max_y,
        }
    if isinstance(val, LuaRange):
        return {"from": val.from_, "to": val.to}
    if isinstance(val, LuaSet):
        return list(val.items)
    if isinstance(val, LuaColor):
        d: dict[str, Any] = {"r": val.r, "g": val.g, "b": val.b, "a": val.a}
        if val.roughness is not None:
            d["roughness"] = val.roughness
        if val.metallic is not None:
            d["metallic"] = val.metallic
        return d
    if isinstance(val, LuaFunction):
        return {"$type": "lua_function", "source": val.source}
    if isinstance(val, LuaExpr):
        return {"$type": "lua_expr", "expr": val.expr}
    if isinstance(val, PlaceObjNode):
        res: dict[str, Any] = {"class": val.class_name}
        for k, v in val.fields.items():
            res[k] = serialize_value(
                v, loc, params=params, text_mode=text_mode, preset_names=preset_names
            )
        if val.children:
            res["children"] = [
                serialize_value(
                    c, loc, params=params, text_mode=text_mode, preset_names=preset_names
                )
                for c in val.children
            ]
        return res
    if isinstance(val, list):
        return [
            serialize_value(
                item, loc, params=params, text_mode=text_mode, preset_names=preset_names
            )
            for item in val
        ]
    if isinstance(val, dict):
        return {
            str(k): serialize_value(
                v, loc, params=params, text_mode=text_mode, preset_names=preset_names
            )
            for k, v in val.items()
        }
    return str(val)


def int_to_rgba(color_int: int | None) -> dict[str, Any] | None:
    """Decode a Haemimont packed 32-bit ARGB color integer into RGBA + hex."""
    if not isinstance(color_int, int):
        return None
    u = color_int & 0xFFFFFFFF
    a = (u >> 24) & 0xFF
    r = (u >> 16) & 0xFF
    g = (u >> 8) & 0xFF
    b = u & 0xFF
    return {"r": r, "g": g, "b": b, "a": a, "hex": f"#{r:02X}{g:02X}{b:02X}"}


def _should_include_base(config: ExtractorConfig) -> bool:
    if config.dlcs is None:
        return True
    return any(d.lower() in ("base", "all") for d in config.dlcs)


class ExtractionContext:
    """Shared cache of parsed presets, localization, MapData, and overlay grids."""

    def __init__(self, config: ExtractorConfig) -> None:
        self.config = config
        self.loc = LocalizationTable.load_for_game(
            local_dir=config.local_dir,
            language=config.language,
            fallback_csv=config.modtools_game_csv,
        )
        self._presets_by_class: dict[str, list[TaggedPreset]] | None = None
        self._constants: list[tuple[str, DefineConstNode]] | None = None
        self._mars_locales: dict[int, str] | None = None
        self._map_data: dict[str, dict[str, Any]] | None = None
        self._overlay: OverlaySampler | None = None
        self._preset_names: dict[tuple[str, str], str] | None = None
        self._tech_unlock_cache: tuple[dict[str, list[str]], dict[str, list[str]]] | None = None

    def _load_all_presets(self) -> dict[str, list[TaggedPreset]]:
        if self._presets_by_class is not None:
            return self._presets_by_class

        buckets: dict[str, list[TaggedPreset]] = {}
        roots: list[tuple[str, Path]] = []
        if _should_include_base(self.config):
            roots.append(("base", self.config.data_dir))
        for dlc_id in self.config.active_dlcs():
            pdir = self.config.dlc_presets_dir(dlc_id)
            if pdir.is_dir():
                roots.append((dlc_id, pdir))

        for source_dlc, root in roots:
            for lua_path in sorted(root.rglob("*.lua")):
                rel = str(lua_path.relative_to(self.config.game_dir))
                text = lua_path.read_text(encoding="utf-8", errors="replace")
                for node in parse_lua_file(text):
                    if isinstance(node, PlaceObjNode):
                        buckets.setdefault(node.class_name, []).append(
                            TaggedPreset(node=node, source_dlc=source_dlc, source_file=rel)
                        )
        self._presets_by_class = buckets
        return buckets

    def get_presets(self, class_name: str) -> list[TaggedPreset]:
        """Return all parsed PlaceObj presets matching class_name in DLC merge order."""
        return self._load_all_presets().get(class_name, [])

    def get_merged_presets(self, class_name: str) -> list[TaggedPreset]:
        """Return presets merged by `id` in base -> alan -> norman -> thomas order."""
        raw = self.get_presets(class_name)
        merged: dict[str, TaggedPreset] = {}
        no_id: list[TaggedPreset] = []
        for item in raw:
            obj_id = item.node.fields.get("id")
            if isinstance(obj_id, str) and obj_id:
                merged[obj_id] = item
            else:
                no_id.append(item)
        return list(merged.values()) + no_id

    def get_preset_names(self) -> dict[tuple[str, str], str]:
        """Build (class_name, id) -> localized display name map for <name(...)> tags."""
        if self._preset_names is not None:
            return self._preset_names
        names: dict[tuple[str, str], str] = {}
        for cls_name in (
            "Resource",
            "PolicyDef",
            "PolicyCategoryDef",
            "LawDef",
            "POI",
            "BuildingTemplate",
            "Tech",
            "FactionDef",
            "MissionSponsorPreset",
            "CropPreset",
            "TraitPreset",
        ):
            for item in self.get_merged_presets(cls_name):
                obj_id = item.node.fields.get("id")
                disp = item.node.fields.get("display_name") or item.node.fields.get("DisplayName")
                if isinstance(obj_id, str) and disp is not None:
                    resolved = self.loc.resolve(disp, text_mode="clean")
                    if isinstance(resolved, str) and resolved:
                        names[(cls_name, obj_id)] = resolved
        self._preset_names = names
        return names

    def get_tech_unlocks(self) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
        """Return (building_id -> [tech_ids], upgrade_id -> [tech_ids])."""
        if self._tech_unlock_cache is not None:
            return self._tech_unlock_cache
        b_unlocks: dict[str, list[str]] = {}
        u_unlocks: dict[str, list[str]] = {}
        for item in self.get_merged_presets("Tech"):
            tid = item.node.fields.get("id")
            if not isinstance(tid, str):
                continue
            for child in item.node.children:
                if not isinstance(child, PlaceObjNode):
                    continue
                if child.class_name == "Effect_TechUnlockBuilding":
                    bld = child.fields.get("Building")
                    if isinstance(bld, str):
                        b_unlocks.setdefault(bld, []).append(tid)
                elif child.class_name == "Effect_UnlockUpgrade":
                    upg = child.fields.get("Upgrade")
                    if isinstance(upg, str):
                        u_unlocks.setdefault(upg, []).append(tid)
        self._tech_unlock_cache = (b_unlocks, u_unlocks)
        return self._tech_unlock_cache

    def get_constants(self) -> list[tuple[str, DefineConstNode]]:
        """Parse DefineConst entries from Lua/__const.lua and active DLC Code/__const.lua."""
        if self._constants is not None:
            return self._constants
        items: list[tuple[str, DefineConstNode]] = []
        paths: list[tuple[str, Path]] = []
        if _should_include_base(self.config):
            paths.append(("base", self.config.lua_dir / "__const.lua"))
        for dlc_id in self.config.active_dlcs():
            paths.append((dlc_id, self.config.dlc_code_dir(dlc_id) / "__const.lua"))
        for source_dlc, p in paths:
            if not p.is_file():
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            for node in parse_lua_file(text):
                if isinstance(node, DefineConstNode):
                    items.append((source_dlc, node))
        self._constants = items
        return items

    def get_mars_locales(self) -> dict[int, str]:
        """Parse MarsLocales.lua mapping locale overlay IDs to localized names."""
        if self._mars_locales is not None:
            return self._mars_locales
        locales: dict[int, str] = {}
        locales_path = self.config.lua_dir / "MarsLocales.lua"
        if locales_path.is_file():
            text = locales_path.read_text(encoding="utf-8", errors="replace")
            tbl = parse_lua_table_assignment(text, "MarsLocales")
            if isinstance(tbl, dict):
                for k, v in tbl.items():
                    if isinstance(k, int):
                        name = self.loc.resolve(v, text_mode="clean")
                        if isinstance(name, str):
                            locales[k] = name
        self._mars_locales = locales
        return locales

    def get_map_data(self) -> dict[str, dict[str, Any]]:
        """Decode all 144 MapData/*.lua bytecode files from Packs/Data.fpk keyed by stem."""
        if self._map_data is not None:
            return self._map_data
        maps: dict[str, dict[str, Any]] = {}
        data_fpk = self.config.packs_dir / "Data.fpk"
        with FLPKArchive(data_fpk) as arc:
            for entry in arc.list_entries():
                if not entry.path.startswith("MapData/") or entry.path == "MapData/__load.lua":
                    continue
                map_id = Path(entry.path).stem
                raw = arc.read_bytes(entry)
                decoded = decode_luac_mapdata(raw, entry.path)
                maps[map_id] = decoded
        self._map_data = maps
        return maps

    def get_overlay_sampler(self) -> OverlaySampler:
        """Lazy-load planetary overlay PNGs from Packs/Textures.fpk."""
        if self._overlay is None:
            self._overlay = OverlaySampler.from_textures_fpk(
                self.config.packs_dir / "Textures.fpk"
            )
        return self._overlay

    def serialize(
        self,
        val: Any,
        *,
        params: dict[str, Any] | None = None,
    ) -> Any:
        return serialize_value(
            val,
            self.loc,
            params=params,
            text_mode=self.config.text_mode,
            preset_names=self.get_preset_names(),
        )

    def resolve_text(
        self,
        val: Any,
        *,
        params: dict[str, Any] | None = None,
    ) -> Any:
        return self.loc.resolve(
            val,
            params=params,
            text_mode=self.config.text_mode,
            preset_names=self.get_preset_names(),
        )


class BaseExtractor(ABC):
    """Abstract base class for a single JSON output category extractor."""

    name: str
    filename: str
    description: str
    compact_default: bool = False

    @abstractmethod
    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        """Extract and return the JSON-serializable payload for this category."""

    def record_count(self, payload: dict[str, Any]) -> int:
        """Compute a concise primary record count for manifest reporting."""
        for key in (self.name, "items", "nodes", "buildings", "coordinates", "maps", "spots"):
            val = payload.get(key)
            if isinstance(val, list):
                return len(val)
        return sum(len(v) for v in payload.values() if isinstance(v, list))
