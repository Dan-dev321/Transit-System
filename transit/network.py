"""A public transport network: its stops, and the routes that call at them.

Stops belong to the network, not to a route. Each route is a list of stop ids, so any
number of routes can share a stop, and moving it moves it for all of them.
"""
import re
from dataclasses import dataclass, field, replace

from transit import settings, vehicles
from transit.geometry import Point, distance_m
from transit.location import Location
from transit.modes import MODES
from transit.vehicles import VehicleType, usual_garage

SAME_STOP_M = 40            # a new stop this close to another one is the same stop
SAME_NAME_M = 150           # stops with one name this close are two sides of one road
NAMED_AFTER_M = 100         # a stop takes the name of a landmark this close

THERE_AND_BACK, LOOP = "there_and_back", "loop"
STREET, OPEN, TUNNEL = "street", "open", "tunnel"
COLORS = ["#c2321f", "#1f6fb5", "#2c8a3d", "#8a3fa0", "#c96a00", "#0d8a8a", "#b0286f", "#6b5a2e"]


@dataclass
class NetworkStop:
    id: str
    name: str
    lat: float
    lon: float
    station: bool = False       # trams and trains can stop here

    @property
    def point(self) -> Point:
        return self.lat, self.lon


@dataclass
class Track:
    """Rails between two stations, used in both directions by any number of lines."""
    id: str
    start: str                  # stop ids
    end: str
    points: list[Point] = field(default_factory=list)       # places it goes through on the way
    kind: str = "street"        # or OPEN or TUNNEL, see tracks.py


@dataclass
class Detour:
    """A point the route must pass through between two stops, made by dragging the line."""
    start: str                  # stop ids, in the order the stops are listed on the route
    end: str
    points: list[Point]


@dataclass
class Shift:
    """Some of a route's vehicles: which type, and when they run. Shifts can overlap.

    Set either `count` or `every`, not both.
    """
    vehicle: str = "large"      # id of a type in the network's garage
    start: int = 6 * 60         # first departure, in minutes after midnight
    end: int = 23 * 60          # last departure; after 24 * 60 is the next morning
    count: int | None = None    # how many vehicles to use, sharing them out evenly
    every: int | None = None    # minutes between departures


@dataclass
class Route:
    id: str
    name: str
    color: str
    shape: str = THERE_AND_BACK
    stops: list[str] = field(default_factory=list)
    detours: list[Detour] = field(default_factory=list)
    shifts: list[Shift] = field(default_factory=lambda: [Shift(every=15)])
    partner: str | None = None  # id of the loop with the same stops the other way round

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
    tracks: list[Track] = field(default_factory=list)

    def vehicle(self, vehicle_id: str) -> VehicleType:
        return next(vehicle for vehicle in self.garage if vehicle.id == vehicle_id)

    def stop(self, stop_id: str) -> NetworkStop:
        return next(stop for stop in self.stops if stop.id == stop_id)


# ---------------------------------------------------------------- changing a network

def tidy(network: Network) -> Network:
    """Remove stops that no route uses, detours between stops that are no longer neighbours, and
    tracks that have lost a station."""
    stations = {stop.id for stop in network.stops if stop.station}
    used = stations | {stop_id for route in network.routes for stop_id in route.stops}
    routes = [replace(route, detours=[d for d in route.detours if d.points and (d.start, d.end) in route.pairs()])
              for route in network.routes]
    tracks = [track for track in network.tracks if {track.start, track.end} <= stations and track.start != track.end]
    return replace(network, stops=[stop for stop in network.stops if stop.id in used], routes=routes, tracks=tracks)


def other_way_round(route: Route) -> tuple[list[str], list[Detour]]:
    """The stops and detours of the same loop in the opposite direction, from the same first stop."""
    stops = route.stops[:1] + route.stops[:0:-1]
    return stops, [Detour(d.end, d.start, d.points[::-1]) for d in reversed(route.detours)]


def match_partners(network: Network, before: Network) -> Network:
    """Keep each pair of partner loops the same, whichever of the two was changed.

    Only the stops and the way between them are shared. Each has its own buses and times.
    """
    routes = {route.id: replace(route) for route in network.routes}
    old = {route.id: (route.stops, route.detours) for route in before.routes}

    def is_pair(route: Route, partner: Route | None) -> bool:
        return partner is not None and partner is not route and partner.partner == route.id and route.shape == partner.shape == LOOP

    pairs = [(route, routes[route.partner]) for route in routes.values() if is_pair(route, routes.get(route.partner))]
    for route in set(routes) - {route.id for route, _ in pairs}:
        routes[route].partner = None            # the other was deleted, or is no longer a loop
    for route, partner in pairs:                # each pair comes up twice, but the second time they match
        if (partner.stops, partner.detours) == other_way_round(route):
            continue
        if (route.stops, route.detours) != old.get(route.id):
            partner.stops, partner.detours = other_way_round(route)
        else:
            route.stops, route.detours = other_way_round(partner)
    return replace(network, routes=list(routes.values()))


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


def station_at(network: Network, location: Location, point: Point) -> NetworkStop:
    """The station to add at a point. A stop that is already there becomes one, so people can change."""
    nearby = nearest_stop(network.stops, point)
    if nearby:
        return replace(nearby, station=True)
    return NetworkStop(_new_id(stop.id for stop in network.stops),
                       _unique(_describe(location, point), {stop.name for stop in network.stops}),
                       round(point[0], 6), round(point[1], 6), station=True)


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
    if network.stop(stop_id).station:
        others = [replace(stop, station=True) if stop.id == target.id else stop for stop in others]
    tracks = [replace(track, start=swap(track.start), end=swap(track.end)) for track in network.tracks]
    return tidy(replace(network, stops=others, routes=routes, tracks=tracks))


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
        if route.shape not in (THERE_AND_BACK, LOOP):
            mistakes.append(f"{route.name} must go there and back, or in a loop.")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", route.color):
            mistakes.append(f"{route.name} has an unknown colour.")
        mistakes += _find_shift_mistakes(route, in_garage)
        runs_on = {MODES[vehicle.mode].runs_on for vehicle in network.garage
                   if vehicle.mode in MODES and vehicle.id in {shift.vehicle for shift in route.shifts}}
        if len(runs_on) > 1:
            mistakes.append(f"{route.name} can't use both buses and vehicles that need tracks.")
    if len({track.id for track in network.tracks}) != len(network.tracks):
        mistakes.append("Two tracks have the same id.")
    for track in network.tracks:
        if not {track.start, track.end} <= set(ids):
            mistakes.append("A track doesn't join two stations.")
        if track.kind not in (STREET, OPEN, TUNNEL):
            mistakes.append("There is an unknown kind of track.")
        if any(len(point) != 2 or not (-90 <= point[0] <= 90 and -180 <= point[1] <= 180) for point in track.points):
            mistakes.append("A track goes off the map.")
    return mistakes


def _find_shift_mistakes(route: Route, in_garage: set[str]) -> list[str]:
    mistakes = [] if route.shifts else [f"{route.name} needs at least one vehicle."]
    for shift in route.shifts:
        if shift.vehicle not in in_garage:
            mistakes.append(f"{route.name} uses a vehicle that isn't in the garage.")
        if not (0 <= shift.start <= shift.end <= 30 * 60 and shift.start < 24 * 60) or shift.end - shift.start > 24 * 60:
            mistakes.append(f"{route.name} must have its last departure after its first, and within a day of it.")
        if (shift.count is None) == (shift.every is None):
            mistakes.append(f"{route.name} needs a number of vehicles, or how often they run.")
        elif not 1 <= (shift.every if shift.count is None else shift.count) <= 240:
            mistakes.append(f"{route.name} needs from 1 to 240 vehicles, or minutes between them.")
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
