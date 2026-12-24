"""Tech tree extractor (2D Relaunched graph, breakthroughs, fields, groups, optional legacy)."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCHEMA_VERSION
from smr_extractor.core.localization import LocalizedText, extract_buildinginfo_refs
from smr_extractor.core.lua_parser import PlaceObjNode
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


def _raw_localized(ctx: ExtractionContext, val: Any) -> str:
    if isinstance(val, LocalizedText):
        if val.untranslated:
            return val.text
        return ctx.loc.lookup(val.loc_id, val.text)
    return val if isinstance(val, str) else ""


def _extract_params(node: PlaceObjNode) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    raw_params = node.fields.get("Parameters")
    param_list: list[dict[str, Any]] = []
    param_map: dict[str, Any] = {}
    if isinstance(raw_params, list):
        for p in raw_params:
            if not isinstance(p, PlaceObjNode):
                continue
            pname = p.fields.get("Name")
            pval = p.fields.get("Value")
            ptype = (
                p.class_name.removeprefix("PresetParam").lower()
                if p.class_name.startswith("PresetParam")
                else p.class_name
            )
            entry: dict[str, Any] = {"name": pname, "type": ptype, "value": pval}
            if "Comment" in p.fields:
                entry["comment"] = p.fields["Comment"]
            param_list.append(entry)
            if isinstance(pname, str) and pval is not None:
                param_map[pname] = pval
    return param_list, param_map


class TechTreeExtractor(BaseExtractor):
    name = "tech_tree"
    filename = "tech_tree.json"
    description = "2D Relaunched tech tree graph, breakthroughs, fields, groups, and map labels"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        include_obsolete = ctx.config.include_obsolete

        # Fields (filter Obsolete unless --include-obsolete)
        fields_out: list[dict[str, Any]] = []
        obsolete_field_ids: set[str] = set()
        for item in ctx.get_merged_presets("TechFieldPreset"):
            f = item.node.fields
            fid = f.get("id")
            is_obs = bool(f.get("Obsolete", False))
            if is_obs:
                if isinstance(fid, str):
                    obsolete_field_ids.add(fid)
                if not include_obsolete:
                    continue
            fields_out.append(
                {
                    "id": fid,
                    "display_name": ctx.resolve_text(f.get("display_name")),
                    "display_name_caps": ctx.resolve_text(f.get("display_name_caps")),
                    "description": ctx.resolve_text(f.get("description")),
                    "discoverable": f.get("discoverable", True),
                    "obsolete": is_obs,
                    "source_dlc": item.source_dlc,
                }
            )

        # Groups (map group_id -> field)
        groups_out: list[dict[str, Any]] = []
        group_to_field: dict[str, str] = {}
        for item in ctx.get_merged_presets("TechGroup"):
            f = item.node.fields
            gid = f.get("id")
            gfield = f.get("group")
            if isinstance(gid, str) and isinstance(gfield, str):
                group_to_field[gid] = gfield
            groups_out.append(
                {
                    "id": gid,
                    "field": gfield,
                    "display_name": ctx.resolve_text(f.get("DisplayName")),
                    "cluster_label": f.get("ClusterLabel"),
                    "cluster_additional_label": f.get("ClusterAdditionalLabel"),
                    "source_dlc": item.source_dlc,
                }
            )

        # Map labels
        map_labels_out: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("XPresetMapLabel"):
            f = item.node.fields
            map_labels_out.append(
                {
                    "id": f.get("id"),
                    "group": f.get("group"),
                    "display_name": ctx.resolve_text(f.get("DisplayName") or f.get("Text")),
                    "map_pos": ctx.serialize(f.get("MapPos")),
                    "source_dlc": item.source_dlc,
                }
            )

        # Tech nodes & breakthroughs
        nodes_out: list[dict[str, Any]] = []
        breakthroughs_out: list[dict[str, Any]] = []
        position_overrides: list[dict[str, Any]] = []
        skipped_ids: set[str] = set()
        reverse_edges: dict[str, list[str]] = {}

        for item in ctx.get_merged_presets("Tech"):
            f = item.node.fields
            tid = f.get("id")
            group = f.get("group")
            if isinstance(group, str) and group.endswith("_PosOverride"):
                position_overrides.append(
                    {
                        "id": tid,
                        "group": group,
                        "map_pos": ctx.serialize(f.get("MapPos")),
                        "source_dlc": item.source_dlc,
                    }
                )
                continue

            param_list, param_map = _extract_params(item.node)
            if "MaxRepeatsCount" in f:
                param_map["MaxRepeatsCount"] = f["MaxRepeatsCount"]

            # Extract <buildinginfo('Id')> references before cleaning text
            raw_desc = _raw_localized(ctx, f.get("Description"))
            raw_short = _raw_localized(ctx, f.get("ShortDescription"))
            referenced_buildings = extract_buildinginfo_refs(f"{raw_desc}\n{raw_short}")

            resolved_desc = ctx.resolve_text(f.get("Description"), params=param_map)
            desc_check = (
                resolved_desc.get("text", "")
                if isinstance(resolved_desc, dict)
                else (resolved_desc or "")
            )
            icon_val = f.get("Icon")
            is_obsolete = bool(f.get("Obsolete", False))
            is_disabled = (not str(desc_check).strip()) and (not str(icon_val or "").strip())

            if not include_obsolete and (is_obsolete or is_disabled):
                if isinstance(tid, str):
                    skipped_ids.add(tid)
                continue

            is_breakthrough = group == "Breakthroughs"

            prereqs: list[str] = []
            raw_req = f.get("RequireTech")
            if isinstance(raw_req, list):
                for conn in raw_req:
                    if isinstance(conn, PlaceObjNode) and isinstance(conn.fields.get("To"), str):
                        target = conn.fields["To"]
                        prereqs.append(target)
                        if isinstance(tid, str):
                            reverse_edges.setdefault(target, []).append(tid)

            effects_out: list[dict[str, Any]] = []
            unlocked_buildings: list[str] = []
            unlocked_upgrades: list[str] = []
            for child in item.node.children:
                if not isinstance(child, PlaceObjNode):
                    continue
                eff = ctx.serialize(child, params=param_map)
                effects_out.append(eff)
                if child.class_name == "Effect_TechUnlockBuilding" and isinstance(
                    child.fields.get("Building"), str
                ):
                    unlocked_buildings.append(child.fields["Building"])
                elif child.class_name == "Effect_UnlockUpgrade" and isinstance(
                    child.fields.get("Upgrade"), str
                ):
                    unlocked_upgrades.append(child.fields["Upgrade"])

            entry: dict[str, Any] = {
                "id": tid,
                "group": group,
                "field": group_to_field.get(group, group) if isinstance(group, str) else None,
                "display_name": ctx.resolve_text(f.get("DisplayName"), params=param_map),
                "short_description": ctx.resolve_text(
                    f.get("ShortDescription"), params=param_map
                ),
                "description": resolved_desc,
                "flavor": ctx.resolve_text(f.get("flavor"), params=param_map),
                "icon": icon_val,
                "is_breakthrough": is_breakthrough,
                "lock_state": f.get("LockState"),
                "unknown": f.get("Unknown", False),
                "can_be_researched": f.get("CanBeResearched", True),
                "map_pos": ctx.serialize(f.get("MapPos")),
                "prerequisites": prereqs,
                "unlocks_nodes": [],
                "parameters": param_list,
                "effects": effects_out,
                "unlocked_buildings": unlocked_buildings,
                "unlocked_upgrades": unlocked_upgrades,
                "referenced_buildings": referenced_buildings,
                "source_dlc": item.source_dlc,
            }
            if include_obsolete:
                entry["obsolete"] = is_obsolete
                entry["disabled"] = is_disabled
            if f.get("Repeatable"):
                entry["repeatable"] = True
            if "MaxRepeatsCount" in f:
                entry["max_repeats_count"] = f["MaxRepeatsCount"]
            if "breakthrough_appear_in" in f:
                entry["breakthrough_appear_in"] = ctx.serialize(f["breakthrough_appear_in"])
            if "Condition" in f:
                entry["condition"] = ctx.serialize(f["Condition"])
            if "OnResearched" in f:
                entry["on_researched"] = ctx.serialize(f["OnResearched"])
            if "Cost" in f:
                entry["cost"] = f["Cost"]

            if is_breakthrough:
                breakthroughs_out.append(entry)
            else:
                nodes_out.append(entry)

        # Strip dangling edges to skipped obsolete/disabled techs and attach reverse edges
        for node_entry in nodes_out:
            if skipped_ids:
                node_entry["prerequisites"] = [
                    p for p in node_entry["prerequisites"] if p not in skipped_ids
                ]
            nid = node_entry["id"]
            if isinstance(nid, str) and nid in reverse_edges:
                node_entry["unlocks_nodes"] = sorted(
                    {u for u in reverse_edges[nid] if u not in skipped_ids}
                )

        nodes_out.sort(key=lambda x: (str(x.get("group") or ""), str(x.get("id") or "")))
        breakthroughs_out.sort(key=lambda x: str(x.get("id") or ""))

        payload: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "fields": fields_out,
            "groups": groups_out,
            "map_labels": map_labels_out,
            "nodes": nodes_out,
            "breakthroughs": breakthroughs_out,
            "position_overrides_count": len(position_overrides),
        }

        if include_obsolete:
            legacy: list[dict[str, Any]] = []
            for item in ctx.get_merged_presets("TechPreset"):
                legacy.append(
                    {
                        **{
                            k: ctx.serialize(v)
                            for k, v in item.node.fields.items()
                        },
                        "source_dlc": item.source_dlc,
                    }
                )
            payload["legacy_tech_presets"] = legacy

        return payload

    def record_count(self, payload: dict[str, Any]) -> int:
        return len(payload.get("nodes", [])) + len(payload.get("breakthroughs", []))
