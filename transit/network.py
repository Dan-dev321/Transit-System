"""A public transport network: its stops, and the routes that call at them.

Stops belong to the network, not to a route. Each route is a list of stop ids, so any
number of routes can share a stop, and moving it moves it for all of them.
"""
import re
from dataclasses import dataclass, field, replace

from transit import settings, vehicles
from transit.geometry import Point, distance_m
from transit.location import Location
from transit.vehicles import VehicleType, usual_garage

SAME_STOP_M = 40            # a new stop this close to another one is the same stop
SAME_NAME_M = 150           # stops with one name this close are two sides of one road
NAMED_AFTER_M = 100         # a stop takes the name of a landmark this close

THERE_AND_BACK, LOOP = "there_and_back", "loop"
COLORS = ["#c2321f", "#1f6fb5", "#2c8a3d", "#8a3fa0", "#c96a00", "#0d8a8a", "#b0286f", "#6b5a2e"]


@dataclass
class NetworkStop:
    id: str
    name: str
    lat: float
    lon: float

    @property
    def point(self) -> Point:
        return self.lat, self.lon


@dataclass
class Detour:
    """A point the route must pass through between two stops, made by dragging the line."""
    start: str                  # stop ids, in the order the stops are listed on the route
    end: str
    points: list[Point]


@dataclass
class Period:
    """Part of the day with its own service. Set either `buses` or `every`, not both."""
    start: int                  # minutes after midnight
    end: int
    buses: int | None = None    # how many vehicles to use, sharing them out evenly
    every: int | None = None    # minutes between departures


@dataclass
class Route:
    id: str
    name: str
    color: str
    vehicle: str = "large"      # id of a type in the network's garage
    shape: str = THERE_AND_BACK
    stops: list[str] = field(default_factory=list)
    detours: list[Detour] = field(default_factory=list)
    first: int = 6 * 60         # first departure, in minutes after midnight
    last: int = 23 * 60         # last departure; after 24 * 60 is the next morning
    every: int = 15             # minutes between departures
    periods: list[Period] = field(default_factory=list)     # if there are any, they replace the three above

    def pairs(self) -> list[tuple[str, str]]:
        """Each pair of neighbouring stops, including the last leg of a loop."""
        ends = self.stops[1:] + (self.stops[:1] if self.shape == LOOP and len(self.stops) > 2 else [])
        return list(zip(self.stops, ends))


@dataclass
class Network:
    name: str
    stops: list[NetworkStop] = field(default_factory=list)
    routes: list[Route] = field(default_factory=list)
    garage: list[VehicleType] = field(default_factory=usual_garage)
    settings: dict[str, float] = field(default_factory=dict)    # only those that were changed

    def vehicle(self, route: Route) -> VehicleType:
        return next(vehicle for vehicle in self.garage if vehicle.id == route.vehicle)

    def stop(self, stop_id: str) -> NetworkStop:
        return next(stop for stop in self.stops if stop.id == stop_id)


# ---------------------------------------------------------------- changing a network

def tidy(network: Network) -> Network:
    """Remove stops that no route uses, and detours between stops that are no longer neighbours."""
    used = {stop_id for route in network.routes for stop_id in route.stops}
    routes = [replace(route, detours=[d for d in route.detours if d.points and (d.start, d.end) in route.pairs()])
              for route in network.routes]
    return replace(network, stops=[stop for stop in network.stops if stop.id in used], routes=routes)


def stop_at(network: Network, location: Location, point: Point, on_road: Point) -> NetworkStop:
    """The stop to use when somebody clicks on the map.

    This is a stop already in the network if there is one close by, so that routes
    connect. Otherwise it is a new one, which the caller must add.

    `on_road` is the nearest place to `point` where the vehicle can go.
    """
    nearby = nearest_stop(network.stops, on_road)
    if nearby:
        return nearby
    # A stop that already exists in real life brings its name and position with it.
    real = nearest_stop(real_stops(location), on_road)
    if real:
        # Its two sides may have been combined, which can move it next to one of ours.
        already_added = nearest_stop(network.stops, real.point)
        if already_added:
            return already_added
        name, position = real.name, real.point
    else:
        name, position = "", on_road
    taken = {stop.name for stop in network.stops}
    return NetworkStop(_new_id(stop.id for stop in network.stops),
                       _unique(name or _describe(location, position), taken),
                       round(position[0], 6), round(position[1], 6))


def move_stop(network: Network, stop_id: str, on_road: Point) -> Network:
    """Move a stop for every route. Dropping it onto another stop joins the two."""
    others = [stop for stop in network.stops if stop.id != stop_id]
    target = nearest_stop(others, on_road)
    if not target:
        moved = replace(network.stop(stop_id), lat=round(on_road[0], 6), lon=round(on_road[1], 6))
        return replace(network, stops=[moved if stop.id == stop_id else stop for stop in network.stops])

    def swap(other_id: str) -> str:
        return target.id if other_id == stop_id else other_id

    routes = []
    for route in network.routes:
        stops = [swap(s) for s in route.stops]
        # The route may already have called at the other stop just before or after.
        stops = [s for i, s in enumerate(stops) if i == 0 or s != stops[i - 1]]
        detours = [replace(d, start=swap(d.start), end=swap(d.end)) for d in route.detours]
        routes.append(replace(route, stops=stops, detours=detours))
    return tidy(replace(network, stops=others, routes=routes))


def nearest_stop(stops: list[NetworkStop], point: Point, within_m: float = SAME_STOP_M) -> NetworkStop | None:
    close = [stop for stop in stops if distance_m(stop.point, point) <= within_m]
    return min(close, key=lambda stop: distance_m(stop.point, point), default=None)


def real_stops(location: Location) -> list[NetworkStop]:
    """The bus and tram stops that already exist, with the two sides of a road combined into one."""
    groups: list[list] = []
    for stop in (stop for stop in location.stops if stop.kind != "train"):
        for group in groups:
            apart = distance_m((stop.lat, stop.lon), (group[0].lat, group[0].lon))
            if apart <= SAME_STOP_M or (stop.name and stop.name == group[0].name and apart <= SAME_NAME_M):
                group.append(stop)
                break
        else:
            groups.append([stop])
    return [
        NetworkStop(f"real{i}", next((stop.name for stop in group if stop.name), ""),
                    sum(stop.lat for stop in group) / len(group), sum(stop.lon for stop in group) / len(group))
        for i, group in enumerate(groups)
    ]


# ---------------------------------------------------------------- checking a network

def find_mistakes(network: Network) -> list[str]:
    """Reasons a network can't be saved. The page shouldn't let these happen."""
    ids = [stop.id for stop in network.stops]
    mistakes = [mistake for mistake in (settings.find_mistake(network.settings, settings.PLAN),
                                        vehicles.find_mistake(network.garage)) if mistake]
    in_garage = {vehicle.id for vehicle in network.garage}
    if len(set(ids)) != len(ids) or len({route.id for route in network.routes}) != len(network.routes):
        mistakes.append("Two stops or routes have the same id.")
    for route in network.routes:
        if not set(route.stops) <= set(ids):
            mistakes.append(f"{route.name} calls at a stop that doesn't exist.")
        if any(a == b for a, b in zip(route.stops, route.stops[1:])):
            mistakes.append(f"{route.name} calls at the same stop twice in a row.")
        if route.vehicle not in in_garage:
            mistakes.append(f"{route.name} uses a vehicle that isn't in the garage.")
        if route.shape not in (THERE_AND_BACK, LOOP):
            mistakes.append(f"{route.name} must go there and back, or in a loop.")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", route.color):
            mistakes.append(f"{route.name} has an unknown colour.")
        if not (0 <= route.first <= route.last <= 30 * 60 and route.first < 24 * 60):
            mistakes.append(f"{route.name} must have its last departure after its first.")
        if not 1 <= route.every <= 240:
            mistakes.append(f"{route.name} must run every 1 to 240 minutes.")
        mistakes += _find_period_mistakes(route)
    return mistakes


def _find_period_mistakes(route: Route) -> list[str]:
    mistakes, free_from = [], 0
    for period in route.periods:
        if not (0 <= period.start < period.end <= 30 * 60 and period.start < 24 * 60):
            mistakes.append(f"{route.name} has a time period that ends before it starts.")
        if period.start < free_from:
            mistakes.append(f"{route.name} has time periods that overlap.")
        free_from = period.end
        if (period.buses is None) == (period.every is None):
            mistakes.append(f"Each time period of {route.name} needs a number of buses, or how often they run.")
        elif not 1 <= (period.buses or period.every) <= 240:
            mistakes.append(f"{route.name} needs from 1 to 240 in each time period.")
    if route.periods and route.periods[-1].end - route.periods[0].start > 24 * 60:
        mistakes.append(f"The time periods of {route.name} add up to more than a day.")
    return mistakes


# ---------------------------------------------------------------- names

def _describe(location: Location, point: Point) -> str:
    """Name a stop after a station or landmark if there is one, otherwise after its street."""
    stations = [(distance_m(point, (s.lat, s.lon)), s.name) for s in location.stops if s.kind == "train" and s.name]
    if stations and min(stations)[0] <= NAMED_AFTER_M:
        name = min(stations)[1]
        return name if "station" in name.lower() else f"{name} station"
    landmarks = [place for place in location.places if place.landmark and place.name]
    near = [(distance_m(point, (p.lat, p.lon)), p.name) for p in landmarks]
    if near and min(near)[0] <= NAMED_AFTER_M:
        return min(near)[1]
    streets = [(min(distance_m(point, p) for p in road.points), road.name) for road in location.roads if road.name]
    return min(streets)[1] if streets else "Stop"


def _unique(name: str, taken: set[str]) -> str:
    if name not in taken:
        return name
    number = 2
    while f"{name} {number}" in taken:
        number += 1
    return f"{name} {number}"


def _new_id(ids) -> str:
    """The next unused id: s1, s2, s3..."""
    numbers = [int(i[1:]) for i in ids if i[1:].isdigit()]
    return f"s{max(numbers, default=0) + 1}"
