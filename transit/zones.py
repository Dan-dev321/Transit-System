"""Divide a location into zones, the starts and ends of every trip.

Working out trips between every pair of buildings would take far too long, so the
map is divided into squares. Gateways are extra zones at the edge, standing for
everywhere outside the circle.
"""
import math
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from transit.assumptions import GATEWAY_WEIGHTS
from transit.geometry import distance_m, to_metres
from transit.location import Location, Road
from transit.population import Capacity

SQUARE_M = 250
MOST_SQUARES = 700          # squares grow in very large areas, to keep things quick
SAME_GATEWAY_M = 200        # the two sides of a dual carriageway are one gateway
COMPASS = ["east", "north-east", "north", "north-west", "west", "south-west", "south", "south-east"]


@dataclass
class Zone:
    name: str
    lat: float
    lon: float
    residents: float = 0
    capacity: dict[str, float] = field(default_factory=dict)    # purpose -> amount
    gateway_weight: float = 0       # 0 for ordinary squares
    is_station: bool = False        # a gateway where people arrive without a car

    @property
    def is_gateway(self) -> bool:
        return self.gateway_weight > 0


def make_zones(location: Location, residents: list[float], capacities: list[Capacity]) -> tuple[list[Zone], list[int]]:
    """Return the zones, and which zone each neighbourhood is in."""
    centre = (location.lat, location.lon)
    positions = [to_metres((item.lat, item.lon), centre) for item in [*location.neighbourhoods, *capacities]]

    size = SQUARE_M
    while len({_square(p, size) for p in positions}) > MOST_SQUARES:
        size *= 1.25
    squares = [_square(p, size) for p in positions]
    home_squares, place_squares = squares[:len(residents)], squares[len(residents):]

    homes_in, places_in = defaultdict(list), defaultdict(list)
    for i, square in enumerate(home_squares):
        homes_in[square].append(i)
    for i, square in enumerate(place_squares):
        places_in[square].append(i)

    order = sorted(set(squares))
    zones = [
        _make_square(
            [(location.neighbourhoods[i], residents[i]) for i in homes_in[square]],
            [capacities[i] for i in places_in[square]],
        ) for square in order
    ]
    for zone in zones:
        zone.name = zone.name or _nearest_street(zone, location.roads)
    number = {square: i for i, square in enumerate(order)}
    return zones + find_gateways(location), [number[square] for square in home_squares]


def _square(position: tuple[float, float], size: float) -> tuple[int, int]:
    return math.floor(position[0] / size), math.floor(position[1] / size)


def _make_square(homes: list, places: list[Capacity]) -> Zone:
    capacity = defaultdict(float)
    for place in places:
        for purpose, amount in place.amounts.items():
            capacity[purpose] += amount

    # Put the zone where most of its people are, not in the middle of the square.
    weighted = [(home, people) for home, people in homes] + [(p, sum(p.amounts.values())) for p in places]
    total = sum(weight for _, weight in weighted) or 1
    lat = sum(item.lat * weight for item, weight in weighted) / total
    lon = sum(item.lon * weight for item, weight in weighted) / total

    # Name it after its busiest place or its largest street, whichever has more people.
    named = [(weight, item.name) for item, weight in weighted if item.name]
    name = max(named)[1] if named else ""
    return Zone(name, round(lat, 6), round(lon, 6), sum(people for _, people in homes), dict(capacity))


def _nearest_street(zone: Zone, roads: list[Road]) -> str:
    """Describe an area where nothing has a name, such as an industrial estate."""
    named = [road for road in roads if road.name]
    if not named:
        return "Unnamed area"
    here = (zone.lat, zone.lon)
    return "Near " + min(named, key=lambda road: distance_m(here, road.points[len(road.points) // 2])).name


# ---------------------------------------------------------------- gateways

def find_gateways(location: Location) -> list[Zone]:
    """Find where people can enter: main roads crossing the edge, and train stations."""
    centre = (location.lat, location.lon)
    candidates = []
    for road in location.roads:
        weight = GATEWAY_WEIGHTS.get(road.kind)
        if not weight:
            continue
        # A road that was cut at the edge has a negative id at that end.
        for junction, point in ((road.start, road.points[0]), (road.end, road.points[-1])):
            if junction < 0:
                candidates.append((weight, road.name or "Main road", point, False))
    for stop in location.stops:
        if stop.kind == "train":
            name = stop.name if "station" in stop.name.lower() else f"{stop.name} station".strip()
            candidates.append((GATEWAY_WEIGHTS["train"], name, (stop.lat, stop.lon), True))

    gateways = []
    for weight, name, point, is_station in sorted(candidates, key=lambda candidate: -candidate[0]):
        if any(distance_m(point, (g.lat, g.lon)) < SAME_GATEWAY_M for g in gateways):
            continue
        if not is_station:
            name = f"{name} ({_direction(point, centre)})"
        gateways.append(Zone(name, point[0], point[1], gateway_weight=weight, is_station=is_station))
    return gateways


def _direction(point, centre) -> str:
    east, north = to_metres(point, centre)
    return COMPASS[round(math.atan2(north, east) / (math.pi / 4)) % 8]


def distances_between(zones: list[Zone], centre) -> np.ndarray:
    """Straight-line distance in metres from every zone to every other."""
    positions = np.array([to_metres((zone.lat, zone.lon), centre) for zone in zones]).reshape(-1, 2)
    apart = np.linalg.norm(positions[:, None] - positions[None, :], axis=2)
    # A trip within one square still covers some ground.
    return np.maximum(apart, SQUARE_M / 2)
