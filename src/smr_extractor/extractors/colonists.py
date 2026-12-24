"""Colonist metadata extractor combining specializations, age groups, interests, work types, stat impacts, and death reasons."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from smr_extractor.config import SCALE_STAT, SCHEMA_VERSION, scale_number
from smr_extractor.core.lua_parser import parse_lua_table_assignment
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext

_STAT_KEYS: tuple[tuple[str, str], ...] = (
    ("Comfort", "comfort"),
    ("Health", "health"),
    ("Morale", "morale"),
    ("Sanity", "sanity"),
)


def _read_lua_table(ctx: ExtractionContext, filename: str, var_name: str) -> Any:
    path = ctx.config.lua_dir / filename
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    return parse_lua_table_assignment(text, var_name)


class ColonistsExtractor(BaseExtractor):
    name = "colonists"
    filename = "colonists.json"
    description = (
        "Colonist specializations, age groups, interests, work types, stat impacts, and death reasons"
    )

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        # Load Lua definition tables
        spec_tbl = _read_lua_table(ctx, "Specialization.lua", "const.ColonistSpecialization") or {}
        age_tbl = _read_lua_table(ctx, "_GameConst.lua", "const.ColonistAgeGroups") or {}
        weights_tbl = _read_lua_table(ctx, "_GameConst.lua", "const.ApplicantsWeights") or []
        death_tbl = _read_lua_table(ctx, "_GameConst.lua", "DeathReasons") or {}
        service_list = _read_lua_table(ctx, "Interests.lua", "ServiceInterestsList") or []
        interests_tbl = _read_lua_table(ctx, "Interests.lua", "Interests") or {}
        base_interests_raw = _read_lua_table(ctx, "Interests.lua", "BaseInterests") or []

        base_interests: list[str] = (
            [str(x) for x in base_interests_raw] if isinstance(base_interests_raw, list) else []
        )
        base_interest_set = set(base_interests)

        # Applicant age weights: list of [age_id, weight]
        applicant_weights: dict[str, int | float] = {}
        if isinstance(weights_tbl, list):
            for pair in weights_tbl:
                if isinstance(pair, list) and len(pair) >= 2 and isinstance(pair[0], str):
                    applicant_weights[pair[0]] = pair[1]

        # Index TraitPreset entries for Specialization and Age Group enrichment
        spec_traits: dict[str, tuple[dict[str, Any], str]] = {}
        age_traits: dict[str, tuple[dict[str, Any], str]] = {}
        for item in ctx.get_merged_presets("TraitPreset"):
            f = item.node.fields
            tid = f.get("id")
            if not isinstance(tid, str):
                continue
            grp = f.get("group")
            if grp == "Specialization":
                spec_traits[tid] = (f, item.source_dlc)
            elif grp == "Age Group":
                age_traits[tid] = (f, item.source_dlc)

        # Cross-link BuildingTemplate workplaces by specialist field
        workplaces_by_spec: dict[str, list[str]] = defaultdict(list)
        for item in ctx.get_merged_presets("BuildingTemplate"):
            f = item.node.fields
            bid = f.get("id")
            spec = f.get("specialist")
            if isinstance(bid, str) and isinstance(spec, str) and spec:
                workplaces_by_spec[spec].append(bid)

        # 1. Specializations
        specializations: list[dict[str, Any]] = []
        if isinstance(spec_tbl, dict):
            for sid, info in spec_tbl.items():
                if not isinstance(info, dict):
                    continue
                trait_f, source_dlc = spec_traits.get(str(sid), ({}, "base"))
                add_int = trait_f.get("add_interest") or None
                rem_int = trait_f.get("remove_interest") or None
                default_ints = [i for i in base_interests if i != rem_int]
                if isinstance(add_int, str) and add_int and add_int not in default_ints:
                    default_ints.append(add_int)

                specializations.append(
                    {
                        "id": str(sid),
                        "display_name": ctx.resolve_text(info.get("display_name")),
                        "display_name_plural": ctx.resolve_text(info.get("display_name_plural")),
                        "display_name_capital": ctx.resolve_text(info.get("display_name_capital")),
                        "description": ctx.resolve_text(info.get("description")),
                        "trait_description": ctx.resolve_text(trait_f.get("description")),
                        "icon": info.get("display_icon"),
                        "sort_key": info.get("sort_key"),
                        "add_interest": add_int,
                        "remove_interest": rem_int,
                        "default_interests": default_ints,
                        "workplaces": sorted(set(workplaces_by_spec.get(str(sid), []))),
                        "source_dlc": source_dlc,
                    }
                )
        specializations.sort(key=lambda x: (x.get("sort_key") or 0, str(x.get("id") or "")))

        # 2. Age Groups
        age_groups: list[dict[str, Any]] = []
        if isinstance(age_tbl, dict):
            for aid, info in age_tbl.items():
                if not isinstance(info, dict):
                    continue
                trait_f, source_dlc = age_traits.get(str(aid), ({}, "base"))
                next_grp = info.get("next_agegroup")
                age_groups.append(
                    {
                        "id": str(aid),
                        "display_name": ctx.resolve_text(info.get("display_name")),
                        "description": ctx.resolve_text(info.get("description")),
                        "trait_description": ctx.resolve_text(trait_f.get("description")),
                        "min_age_sols": info.get("min"),
                        "next_age_group": next_grp if isinstance(next_grp, str) else None,
                        "applicant_weight": applicant_weights.get(str(aid), 0),
                        "source_dlc": source_dlc,
                    }
                )
        age_groups.sort(key=lambda x: x.get("min_age_sols") or 0)

        # 3. Interests
        interests: list[dict[str, Any]] = []
        seen_interests: set[str] = set()
        ordered_ids: list[str] = (
            [str(x) for x in service_list] if isinstance(service_list, list) else []
        )
        if isinstance(interests_tbl, dict):
            for k in interests_tbl:
                ks = str(k)
                if ks not in ordered_ids:
                    ordered_ids.append(ks)
        for iid in ordered_ids:
            if iid in seen_interests:
                continue
            seen_interests.add(iid)
            info = interests_tbl.get(iid, {}) if isinstance(interests_tbl, dict) else {}
            disp = info.get("display_name") if isinstance(info, dict) else None
            interests.append(
                {
                    "id": iid,
                    "display_name": ctx.resolve_text(disp),
                    "is_base_interest": iid in base_interest_set,
                }
            )

        # 4. Work Types
        work_types: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("WorkTypeDef"):
            f = item.node.fields
            entry: dict[str, Any] = {
                "id": f.get("id"),
                "group": f.get("group"),
                "explanation": ctx.resolve_text(f.get("Explanation")),
            }
            for src_key, dst_key in _STAT_KEYS:
                if src_key in f:
                    entry[dst_key] = scale_number(f[src_key], SCALE_STAT)
            entry["source_dlc"] = item.source_dlc
            work_types.append(entry)
        work_types.sort(key=lambda x: str(x.get("id") or ""))

        # 5. Stats Impacts (Rest & Work End)
        def _dump_impacts(class_name: str) -> list[dict[str, Any]]:
            rows: list[dict[str, Any]] = []
            for item in ctx.get_merged_presets(class_name):
                f = item.node.fields
                row: dict[str, Any] = {
                    "id": f.get("id"),
                    "explanation": ctx.resolve_text(f.get("Explanation")),
                }
                for src_key, dst_key in _STAT_KEYS:
                    if src_key in f:
                        row[dst_key] = scale_number(f[src_key], SCALE_STAT)
                if "SortKey" in f:
                    row["sort_key"] = f["SortKey"]
                if "Condition" in f:
                    row["condition"] = ctx.serialize(f["Condition"])
                if "ApplyStats" in f:
                    row["apply_stats"] = ctx.serialize(f["ApplyStats"])
                row["source_dlc"] = item.source_dlc
                rows.append(row)
            rows.sort(key=lambda x: (x.get("sort_key") or 0, str(x.get("id") or "")))
            return rows

        stats_impacts = {
            "rest": _dump_impacts("StatsImpactRest"),
            "work_end": _dump_impacts("StatsImpactWorkEnd"),
        }

        # 6. Death Reasons
        death_reasons: list[dict[str, Any]] = []
        if isinstance(death_tbl, dict):
            for did, disp in death_tbl.items():
                death_reasons.append(
                    {
                        "id": str(did),
                        "display_name": ctx.resolve_text(disp),
                    }
                )
        death_reasons.sort(key=lambda x: str(x.get("id") or ""))

        return {
            "schema_version": SCHEMA_VERSION,
            "specializations": specializations,
            "age_groups": age_groups,
            "interests": interests,
            "work_types": work_types,
            "stats_impacts": stats_impacts,
            "death_reasons": death_reasons,
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return (
            len(payload.get("specializations", []))
            + len(payload.get("age_groups", []))
            + len(payload.get("interests", []))
            + len(payload.get("work_types", []))
        )
