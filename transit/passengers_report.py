"""Turn Passengers into plain lists and dictionaries that can be sent to the page."""
from collections import defaultdict

import numpy as np

from transit.demand import Demand
from transit.lines import Line, Pathfinders
from transit.network import Network
from transit.passengers import Passengers
from transit.settings import make_rules

MOST_AREAS = 5
LONGEST_GAP_MIN = 240           # after a longer gap than this, the route has simply stopped for a while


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
        "lines": {route.id: _describe_route([(line, use) for line, use in zip(lines, result.lines) if line.route.id == route.id], rules)
                  for route in network.routes},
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


def _describe_route(used: list[tuple], rules) -> dict:
    """Add up the lines of one route. Each is a (Line, LineUse)."""
    boardings, income = (sum(getattr(use, name) for _, use in used) for name in ("boardings", "income"))
    costs = {part: round(sum(use.costs[part] for _, use in used)) for part in used[0][1].costs}
    line, use = max(used, key=lambda pair: pair[1].fullest / pair[0].vehicle.capacity)      # whichever gets fullest
    return {
        "boardings": round(boardings), "income": round(income), "costs": costs, "cost": sum(costs.values()),
        "wait_min": _usual_wait([line for line, _ in used], rules),
        # As percentages, because the vehicles can be different sizes.
        "fullness": [round(100 * max(use.fullness[hour] / line.vehicle.capacity for line, use in used)) for hour in range(24)],
        "fullest": round(use.fullest), "fullest_hour": use.fullest_hour, "fullest_vehicle": line.vehicle.id, "capacity": line.vehicle.capacity,
        "kinds": [{"vehicle": line.vehicle.id, "boardings": round(use.boardings), "cost": round(use.cost), "fullest": round(use.fullest)}
                  for line, use in used],
    }


def _usual_wait(lines: list[Line], rules) -> int | None:
    """Minutes people wait for this route on average, whichever type of vehicle comes.

    In a gap of g minutes, people wait g / 2 on average, unless they look up the time first.
    More people turn up in a long gap than a short one, so each gap counts g times.
    """
    times = sorted(time for line in lines for time in line.timetable.times)
    gaps = [after - before for before, after in zip(times, times[1:])]
    gaps = [gap for gap in gaps if gap <= LONGEST_GAP_MIN]
    if not sum(gaps):
        return None
    return round(sum(gap * min(gap / 2, rules.longest_wait) for gap in gaps) / sum(gaps))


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
