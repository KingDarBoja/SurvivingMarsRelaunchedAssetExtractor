"""Crops, meals, production recipes, and ingredients extractor (Feeding The Future DLC)."""

from __future__ import annotations

from typing import Any

from smr_extractor.config import (
    SCALE_RESOURCES,
    SCALE_SOLS,
    SCHEMA_VERSION,
    scale_number,
)
from smr_extractor.extractors.base import BaseExtractor, ExtractionContext


class CropsAndMealsExtractor(BaseExtractor):
    name = "crops_and_meals"
    filename = "crops_and_meals.json"
    description = "Farm crops, meals, production recipes, and culinary ingredients"

    def extract(self, ctx: ExtractionContext) -> dict[str, Any]:
        crops: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("CropPreset"):
            f = item.node.fields
            raw_outputs = f.get("OutputResources")
            outputs: list[dict[str, Any]] = []
            if isinstance(raw_outputs, list):
                for out in raw_outputs:
                    if isinstance(out, dict):
                        outputs.append(
                            {
                                "resource": out.get("resource"),
                                "amount": scale_number(out.get("amount"), SCALE_RESOURCES),
                            }
                        )
            entry: dict[str, Any] = {
                "id": f.get("id"),
                "display_name": ctx.resolve_text(f.get("DisplayName")),
                "description": ctx.resolve_text(f.get("Desc")),
                "group": f.get("group"),
                "farm_class": f.get("FarmClass"),
                "crop_entity": f.get("CropEntity"),
                "icon": f.get("icon"),
                "sort_key": f.get("SortKey"),
                "growth_time_sols": scale_number(f.get("GrowthTime"), SCALE_SOLS),
                "initial_growth_time_sols": scale_number(
                    f.get("InitialGrowthTime"), SCALE_SOLS
                ),
                "water_demand": scale_number(f.get("WaterDemand"), SCALE_RESOURCES),
                "oxygen_production": scale_number(
                    f.get("OxygenProduction"), SCALE_RESOURCES
                ),
                "soil_demand": f.get("SoilDemand"),
                "soil_effect": f.get("SoilEffect"),
                "output_resources": outputs,
                "source_dlc": item.source_dlc,
            }
            if "FoodOutput" in f:
                entry["food_output"] = scale_number(f["FoodOutput"], SCALE_RESOURCES)
            if "TechLocked" in f:
                entry["tech_locked"] = f["TechLocked"]
            crops.append(entry)
        crops.sort(key=lambda x: (str(x.get("group") or ""), str(x.get("id") or "")))

        meals: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("Meal"):
            meals.append(
                {
                    **{k: ctx.serialize(v) for k, v in item.node.fields.items()},
                    "source_dlc": item.source_dlc,
                }
            )
        meals.sort(key=lambda x: str(x.get("id") or ""))

        recipes: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("ResourceProductionRecipe"):
            recipes.append(
                {
                    **{k: ctx.serialize(v) for k, v in item.node.fields.items()},
                    "source_dlc": item.source_dlc,
                }
            )
        recipes.sort(key=lambda x: str(x.get("id") or ""))

        ingredients: list[dict[str, Any]] = []
        for item in ctx.get_merged_presets("ResourceIngredient"):
            ingredients.append(
                {
                    **{k: ctx.serialize(v) for k, v in item.node.fields.items()},
                    "source_dlc": item.source_dlc,
                }
            )
        ingredients.sort(key=lambda x: str(x.get("id") or ""))

        return {
            "schema_version": SCHEMA_VERSION,
            "crops": crops,
            "meals": meals,
            "recipes": recipes,
            "ingredients": ingredients,
        }

    def record_count(self, payload: dict[str, Any]) -> int:
        return len(payload.get("crops", [])) + len(payload.get("meals", []))
