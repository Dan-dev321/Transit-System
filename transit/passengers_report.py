"""Turn Passengers into plain lists and dictionaries that can be sent to the page."""
from collections import defaultdict

import numpy as np

from transit.demand import Demand
from transit.lines import Line, Pathfinders
from transit.network import Network
from transit.passengers import Passengers
from transit.settings import make_rules

MOST_AREAS = 5


def describe_passengers(result: Passengers, demand: Demand, network: Network, lines: list[Line],
                        pathfinders: Pathfinders, rules=make_rules()) -> dict:
    residents = np.array(demand.people.neighbourhood_residents)
    walk = result.walk_from_homes
    cost = result.fixed_cost + sum(use.cost for use in result.lines)
    boardings = sum(use.boardings for use in result.lines)
    return {
        "riders": round(result.riders),
        "share": _percent(result.riders, result.could_switch),
        "by_hour": [round(riders) for riders in result.riders_by_hour],
        "by_purpose": [{"label": purpose.label, "people": round(result.riders_by_purpose[purpose.id])}
                       for purpose in demand.day.purposes],
        "walk_min": round(result.average_walk_min, 1),
        "wait_min": round(result.average_wait_min, 1),
        "ride_min": round(result.average_ride_min, 1),
        "vehicles_each": round(result.vehicles_each, 2),
        "cost": round(cost),
        "income": round(result.income),
        "fixed_cost": round(result.fixed_cost),
        "cost_each": round(cost / result.riders, 2) if result.riders >= 1 else None,
        "boardings": round(boardings),
        "warnings": result.warnings,
        "lines": {
            line.route.id: {
                "boardings": round(use.boardings), "fullest": round(use.fullest), "fullest_hour": use.fullest_hour,
                "fullness": [round(people) for people in use.fullness], "costs": {part: round(cost) for part, cost in use.costs.items()},
                "wait_min": _usual_wait(line, rules),
                "capacity": line.vehicle.capacity, "cost": round(use.cost), "income": round(use.income),
                "cost_each": round(use.cost / use.boardings, 2) if use.boardings >= 1 else None,
            } for line, use in zip(lines, result.lines)
        },
        "stops": {stop.id: round(count) for stop, count in zip(network.stops, result.stop_boardings)},
        "easy_walk_min": rules.easy_walk, "longest_walk_min": rules.longest_walk,
        # Rounded up, so that nobody is said to be closer than they are. None means there are no stops.
        "walk_from_homes": [int(np.ceil(minutes)) if np.isfinite(minutes) else None for minutes in walk],
        "easy_walk_percent": _percent(residents[walk <= rules.easy_walk].sum(), residents.sum()),
        "too_far_percent": _percent(residents[walk > rules.longest_walk].sum(), residents.sum()),
        "far_areas": _far_areas(demand, residents, walk, rules.easy_walk),
        "loads": _loads_by_road(result, lines, pathfinders),
    }


def _far_areas(demand: Demand, residents: np.ndarray, walk: np.ndarray, easy_walk: float) -> list[dict]:
    """The areas with the most residents who don't have an easy walk to a stop."""
    missing = defaultdict(float)
    for people, minutes, zone in zip(residents, walk, demand.people.neighbourhood_zones):
        if minutes > easy_walk:
            missing[zone] += people
    worst = sorted(missing, key=missing.get, reverse=True)[:MOST_AREAS]
    zones = demand.people.zones
    return [{"label": zones[zone].name, "people": round(missing[zone]), "lat": zones[zone].lat, "lon": zones[zone].lon}
            for zone in worst]


def _usual_wait(line: Line, rules) -> int | None:
    """Minutes people wait for this route on average, over the whole day.

    It is half the gap between departures, unless they look up the time first.
    """
    spells = line.timetable.spells
    minutes = sum(spell.end - spell.start for spell in spells)
    if not minutes:
        return None
    gap = sum((spell.end - spell.start) * spell.every for spell in spells) / minutes
    return round(min(gap / 2, rules.longest_wait))


def _loads_by_road(result: Passengers, lines: list[Line], pathfinders: Pathfinders) -> list[dict]:
    """How many people travel along each piece of road in each direction, on any route."""
    people, places = defaultdict(float), {}
    for line, both_ways in zip(lines, result.leg_loads):
        for legs, loads in zip((line.out, line.back), both_ways):
            for leg, load in zip(legs, loads):
                for path in leg.paths:
                    for piece in path.pieces:
                        key = line.mode.runs_on, piece
                        people[key] += load
                        places[key] = pathfinders[line.mode.runs_on]
    return [
        {"people": round(count), "points": [(round(lat, 6), round(lon, 6)) for lat, lon in places[key].points(key[1])]}
        for key, count in people.items() if count >= 1
    ]


def _percent(part: float, whole: float) -> float:
    return round(float(100 * part / whole), 1) if whole > 0 else 0
