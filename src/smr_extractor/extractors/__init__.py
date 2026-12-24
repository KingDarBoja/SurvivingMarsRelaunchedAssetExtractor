"""Registry of all Surviving Mars: Relaunched asset category extractors."""

from __future__ import annotations

from smr_extractor.extractors.achievements import AchievementsExtractor
from smr_extractor.extractors.animals_and_vegetation import AnimalsAndVegetationExtractor
from smr_extractor.extractors.asteroids_and_pois import AsteroidsAndPOIsExtractor
from smr_extractor.extractors.base import BaseExtractor
from smr_extractor.extractors.buildings import BuildingsExtractor
from smr_extractor.extractors.cargo import CargoExtractor
from smr_extractor.extractors.challenges import ChallengesExtractor
from smr_extractor.extractors.colonists import ColonistsExtractor
from smr_extractor.extractors.commanders import CommandersExtractor
from smr_extractor.extractors.constants import ConstantsExtractor
from smr_extractor.extractors.crops_and_meals import CropsAndMealsExtractor
from smr_extractor.extractors.disasters import DisastersExtractor
from smr_extractor.extractors.encyclopedia import EncyclopediaExtractor
from smr_extractor.extractors.factions import FactionsExtractor
from smr_extractor.extractors.game_rules import GameRulesExtractor
from smr_extractor.extractors.landing_spots import LandingSpotsExtractor
from smr_extractor.extractors.laws_and_policies import LawsAndPoliciesExtractor
from smr_extractor.extractors.map_coordinates import MapCoordinatesExtractor
from smr_extractor.extractors.maps import MapsExtractor
from smr_extractor.extractors.milestones import MilestonesExtractor
from smr_extractor.extractors.resources import ResourcesExtractor
from smr_extractor.extractors.sponsors import SponsorsExtractor
from smr_extractor.extractors.story_bits import StoryBitsExtractor
from smr_extractor.extractors.tech_tree import TechTreeExtractor
from smr_extractor.extractors.traits import TraitsExtractor

ALL_EXTRACTORS: tuple[BaseExtractor, ...] = (
    TechTreeExtractor(),
    BuildingsExtractor(),
    MapsExtractor(),
    LandingSpotsExtractor(),
    MapCoordinatesExtractor(),
    SponsorsExtractor(),
    CommandersExtractor(),
    LawsAndPoliciesExtractor(),
    FactionsExtractor(),
    CropsAndMealsExtractor(),
    TraitsExtractor(),
    ColonistsExtractor(),
    CargoExtractor(),
    ResourcesExtractor(),
    GameRulesExtractor(),
    ChallengesExtractor(),
    MilestonesExtractor(),
    DisastersExtractor(),
    AsteroidsAndPOIsExtractor(),
    AnimalsAndVegetationExtractor(),
    StoryBitsExtractor(),
    EncyclopediaExtractor(),
    AchievementsExtractor(),
    ConstantsExtractor(),
)

EXTRACTOR_MAP: dict[str, BaseExtractor] = {ext.name: ext for ext in ALL_EXTRACTORS}


def select_extractors(
    categories: list[str] | None = None,
    *,
    skip_coordinates: bool = False,
) -> list[BaseExtractor]:
    """Return ordered extractor instances matching the requested category filter."""
    if not categories or any(c.lower() == "all" for c in categories):
        selected = list(ALL_EXTRACTORS)
    else:
        selected = []
        for name in categories:
            key = name.strip().lower()
            if not key:
                continue
            if key not in EXTRACTOR_MAP:
                valid = ", ".join(EXTRACTOR_MAP)
                raise ValueError(f"Unknown category {name!r}. Valid categories: {valid}")
            selected.append(EXTRACTOR_MAP[key])
    if skip_coordinates:
        selected = [e for e in selected if e.name != "map_coordinates"]
    return selected
