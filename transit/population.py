"""Estimate how many people each neighbourhood houses and each place can hold."""
from collections import defaultdict
from dataclasses import dataclass, field

from transit import assumptions as guess
from transit.day_types import HEALTH_TRIPS, LEISURE_TRIPS, SHOPPING, STUDY, WORK
from transit.geometry import polygon_area_m2
from transit.land_use import EDUCATION, HEALTH, LEISURE, SHOP, UNKNOWN
from transit.location import Neighbourhood, Place
from transit.surroundings import PointIndex

VISIT_PURPOSES = {SHOP: SHOPPING, LEISURE: LEISURE_TRIPS, HEALTH: HEALTH_TRIPS}


@dataclass
class Capacity:
    """What one place offers: purpose -> jobs, school places or visits a day."""
    lat: float
    lon: float
    name: str
    amounts: dict[str, float] = field(default_factory=dict)


# ---------------------------------------------------------------- residents

def estimate_residents(neighbourhoods: list[Neighbourhood], known_population: float | None = None,
                       people_per_home: float = guess.PEOPLE_PER_HOME) -> list[float]:
    """Residents of each neighbourhood.

    If the real population is known, from a census for example, the estimates are
    scaled so that they add up to it.
    """
    residents = [_homes_in(group) * guess.HOMES_OCCUPIED * people_per_home for group in neighbourhoods]
    total = sum(residents)
    if known_population is not None and total > 0:
        residents = [people * known_population / total for people in residents]
    return residents


def _homes_in(group: Neighbourhood) -> float:
    """Count the homes, treating a very large building as several."""
    footprints = [polygon_area_m2(outline) for outline in group.home_outlines]
    # If storeys were recorded, the total floor area is larger than the ground covered.
    levels = max(guess.LARGE_HOME_LEVELS, group.floor_area_m2 / sum(footprints)) if sum(footprints) else 1
    extra = sum(area * levels / guess.FLOOR_PER_HOME_M2 - 1
                for area in footprints if area > guess.LARGE_HOME_M2)
    return group.homes + extra


# ---------------------------------------------------------------- places

def estimate_capacities(places: list[Place]) -> list[Capacity]:
    """Work out the jobs, school places and visits that each place offers."""
    capacities = []
    for place, floor_m2 in _floor_areas(places):
        amounts = {WORK: floor_m2 / guess.FLOOR_PER_JOB_M2[place.category]}
        if place.category == EDUCATION:
            amounts[STUDY] = floor_m2 / guess.FLOOR_PER_STUDENT_M2
        elif place.category in VISIT_PURPOSES:
            amounts[VISIT_PURPOSES[place.category]] = floor_m2 * guess.VISITS_PER_M2[place.category]
        capacities.append(Capacity(place.lat, place.lon, place.name, amounts))
    return capacities


def _floor_areas(places: list[Place]) -> list[tuple[Place, float]]:
    """Give every place some floor area, without counting any of it twice.

    The same school can be mapped as its grounds, its buildings and a dot, and a
    shopping centre as one building with thirty shops inside. So:
      - places inside a building take a share of that building's floor area, and
        anything they are too small to fill stays with the building itself
      - grounds count only if none of their buildings are on the map
    """
    dots = [p for p in places if not p.is_building and not p.outline]
    buildings = [p for p in places if p.is_building]
    grounds = [p for p in places if not p.is_building and p.outline]

    dot_index = PointIndex([(p.lat, p.lon) for p in dots])
    building_index = PointIndex([(p.lat, p.lon) for p in buildings])
    result, housed = [], set()

    for building in buildings:
        floor_m2 = (building.area_m2 or 0) * (building.levels or 1) or _usual_floor(building)
        inside = [i for i in dot_index.inside([building.outline]) if i not in housed] if building.outline else []
        housed.update(inside)
        left_over = floor_m2
        for occupant in (dots[i] for i in inside):
            share = min(floor_m2 / len(inside), _usual_floor(occupant) * guess.MOST_TIMES_USUAL)
            result.append((occupant, share))
            left_over -= share
        result.append((building, left_over))

    result += [(dot, _usual_floor(dot)) for i, dot in enumerate(dots) if i not in housed]

    for ground in grounds:
        inside = building_index.inside([ground.outline])
        if not any(buildings[i].category == ground.category for i in inside):
            result.append((ground, _usual_floor(ground)))

    return [(place, floor_m2) for place, floor_m2 in result if place.category != UNKNOWN and floor_m2 >= 1]


def _usual_floor(place: Place) -> float:
    return guess.USUAL_FLOOR_BY_TAG_M2.get(place.tag) or guess.USUAL_FLOOR_M2.get(place.category, 0)


def total_capacity(capacities: list[Capacity]) -> dict[str, float]:
    totals = defaultdict(float)
    for capacity in capacities:
        for purpose, amount in capacity.amounts.items():
            totals[purpose] += amount
    return totals
