"""Buildings extractor producing scaled-only JSON cross-linked with tech unlocks."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import SCALE_RESOURCES, SCHEMA_VERSION, scale_number
from smr_extractor.core.lua_parser import PlaceObjNode
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext

# Modifier property IDs stored in resource-scaled units (x1000)
_SCALED_MOD_PROPS = frozenset(
    {
        "electricity_production",
        "electricity_consumption",
        "water_production",
        "water_consumption",
        "air_production",
        "air_consumption",
        "max_water_charge",
        "maintenance_resource_amount",
        "build_points",
        "max_storage",
        "capacity",
    }
)


def _scale_res_dict(obj: Any) -> dict[str, int | float]:
    """Extract and scale a ConstructionCostResList or UpgradeCostList node."""
    out: dict[str, int | float] = {}
    raw_fields: dict[str, Any] = {}
    if isinstance(obj, PlaceObjNode):
        raw_fields = obj.fields
    elif isinstance(obj, dict):
        raw_fields = obj
    for res_name, amount in raw_fields.items():
        if isinstance(amount, (int, float)) and not isinstance(amount, bool):
            scaled = scale_number(amount, SCALE_RESOURCES)
            if scaled is not None:
                out[res_name] = scaled
    return out


class BuildingsExtractor(BaseExtractor):
    name = "buildings"
    filename = "buildings.json"
    description = "Building templates, categories, subcategories, scaled costs, and upgrades"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        bld_unlocks, upg_unlocks = ctx.get_tech_unlocks()

        categories: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("BuildCategory"):
            f = item.node.fields
            categories.append(
                {
                    "id": f.get("id"),
                    "display_name": ctx.resolve_text(f.get("name") or f.get("display_name")),
                    "icon": f.get("img"),
                    "sort_key": f.get("SortKey"),
                    "source_dlc": item.source_dlc,
                }
            )

        subcategories: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("BuildMenuSubcategory"):
            f = item.node.fields
            subcategories.append(
                {
                    "id": f.get("id"),
                    "category": f.get("category"),
                    "display_name": ctx.resolve_text(
                        f.get("display_name") or f.get("build_name")
                    ),
                    "description": ctx.resolve_text(f.get("description")),
                    "icon": f.get("icon"),
                    "sort_key": f.get("SortKey"),
                    "source_dlc": item.source_dlc,
                }
            )

        buildings: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("BuildingTemplate"):
            f = item.node.fields
            bid = f.get("id")

            # Legacy construction_cost_<Res> fallback + Relaunched ConstructionCostResList
            construction_cost = _scale_res_dict(f.get("construction_cost"))
            for k, v in f.items():
                if k.startswith("construction_cost_") and isinstance(v, (int, float)):
                    res_name = k.removeprefix("construction_cost_")
                    scaled = scale_number(v, SCALE_RESOURCES)
                    if scaled is not None:
                        construction_cost[res_name] = scaled

            # Upgrades (with scaled costs and modifier interpolation params)
            upgrades_out: list[dict[str, Any]] = []
            raw_upgrades = f.get("upgrades")
            if isinstance(raw_upgrades, list):
                for upg in raw_upgrades:
                    if not isinstance(upg, PlaceObjNode):
                        continue
                    uf = upg.fields
                    uid = uf.get("id")
                    upg_params: dict[str, Any] = {}
                    mods_out: list[dict[str, Any]] = []
                    raw_mods = uf.get("modifiers")
                    if isinstance(raw_mods, list):
                        for m_idx, mod in enumerate(raw_mods, start=1):
                            if not isinstance(mod, PlaceObjNode):
                                continue
                            mf = mod.fields
                            prop_id = mf.get("mod_prop_id")
                            add_val = mf.get("add_value")
                            pct_val = mf.get("percent")
                            if isinstance(add_val, (int, float)):
                                upg_params[f"upgrade1_add_value_{m_idx}"] = add_val
                                upg_params[f"upgrade_add_value_{m_idx}"] = add_val
                            mod_entry: dict[str, Any] = {"prop": prop_id}
                            if add_val is not None:
                                if isinstance(prop_id, str) and prop_id in _SCALED_MOD_PROPS:
                                    mod_entry["add_value"] = scale_number(add_val, SCALE_RESOURCES)
                                else:
                                    mod_entry["add_value"] = add_val
                            if pct_val is not None:
                                mod_entry["percent"] = pct_val
                            mods_out.append(mod_entry)

                    upgrades_out.append(
                        {
                            "id": uid,
                            "display_name": ctx.resolve_text(
                                uf.get("display_name"), params=upg_params
                            ),
                            "description": ctx.resolve_text(
                                uf.get("description"), params=upg_params
                            ),
                            "icon": uf.get("icon"),
                            "can_disable": uf.get("can_disable", True),
                            "cost": _scale_res_dict(uf.get("upgrade_cost")),
                            "modifiers": mods_out,
                            "unlocked_by_tech": (
                                sorted(set(upg_unlocks.get(uid, [])))
                                if isinstance(uid, str)
                                else []
                            ),
                        }
                    )

            entry: dict[str, Any] = {
                "id": bid,
                "display_name": ctx.resolve_text(f.get("display_name")),
                "display_name_pl": ctx.resolve_text(f.get("display_name_pl")),
                "description": ctx.resolve_text(f.get("description")),
                "category": f.get("build_category"),
                "subcategory": f.get("build_subcategory"),
                "group": f.get("group"),
                "object_class": f.get("object_class"),
                "entity": f.get("entity"),
                "icon": f.get("display_icon"),
                "encyclopedia_id": f.get("encyclopedia_id"),
                "encyclopedia_image": f.get("encyclopedia_image"),
                "wonder": bool(f.get("wonder", False)),
                "build_once": bool(f.get("build_once", False)),
                "dome_forbidden": bool(f.get("dome_forbidden", False)),
                "dome_required": bool(f.get("dome_required", False)),
                "can_refab": f.get("can_refab", True),
                "build_points": scale_number(f.get("build_points"), SCALE_RESOURCES),
                "construction_cost": construction_cost,
                "maintenance": {
                    "resource": f.get("maintenance_resource_type"),
                    "amount": scale_number(
                        f.get("maintenance_resource_amount"), SCALE_RESOURCES
                    ),
                },
                "production": {
                    k: scale_number(f.get(v), SCALE_RESOURCES)
                    for k, v in (
                        ("electricity", "electricity_production"),
                        ("water", "water_production"),
                        ("air", "air_production"),
                    )
                    if v in f
                },
                "consumption": {
                    k: scale_number(f.get(v), SCALE_RESOURCES)
                    for k, v in (
                        ("electricity", "electricity_consumption"),
                        ("water", "water_consumption"),
                        ("air", "air_consumption"),
                        ("max_water_charge", "max_water_charge"),
                    )
                    if v in f
                },
                "custom_labels": ctx.serialize(f.get("custom_labels", [])),
                "unlocked_by_tech": (
                    sorted(set(bld_unlocks.get(bid, []))) if isinstance(bid, str) else []
                ),
                "upgrades": upgrades_out,
                "source_dlc": item.source_dlc,
            }
            if "max_workers" in f:
                entry["max_workers"] = f["max_workers"]
            if "specialist" in f:
                entry["specialist"] = f["specialist"]
            if "capacity" in f:
                entry["capacity"] = f["capacity"]
            if "max_storage" in f:
                entry["max_storage"] = scale_number(f["max_storage"], SCALE_RESOURCES)
            if "service_comfort" in f:
                entry["service_comfort"] = scale_number(f["service_comfort"], SCALE_RESOURCES)
            if "comfort_increase" in f:
                entry["comfort_increase"] = scale_number(f["comfort_increase"], SCALE_RESOURCES)
            if "sponsor_name1" in f:
                entry["sponsor_locked"] = [
                    f[f"sponsor_name{i}"] for i in range(1, 5) if f.get(f"sponsor_name{i}")
                ]
            if "achievement" in f:
                entry["achievement"] = f["achievement"]
            buildings.append(entry)

        buildings.sort(key=lambda x: str(x.get("id") or ""))
        return {
            "schema_version": SCHEMA_VERSION,
            "categories": categories,
            "subcategories": subcategories,
            "buildings": buildings,
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return len(payload.get("buildings", []))
