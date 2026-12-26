"""Work out the path and timetable of each route.

A route only says which stops to call at. This finds the way between them, using
whichever pathfinder suits the route's kind of transport.
"""
import math
from dataclasses import dataclass

from transit.location import Location
from transit.modes import MODES, Mode
from transit.network import LOOP, Network, Route
from transit.road_paths import Path, RoadPaths

# What a mode runs on -> the class that finds paths for it.
PATHFINDERS = {"roads": RoadPaths}

BREAK_SHARE = 0.1       # rest at the end of the line, as a share of the journey


@dataclass
class Leg:
    """The journey from one stop to the next."""
    start: str
    end: str
    paths: list[Path]           # more than one if there are detours

    @property
    def seconds(self) -> float:
        return sum(path.seconds for path in self.paths)

    @property
    def metres(self) -> float:
        return sum(path.metres for path in self.paths)


@dataclass
class Line:
    """A route with its path filled in. `back` is empty for a loop."""
    route: Route
    mode: Mode
    out: list[Leg]
    back: list[Leg]


@dataclass
class Timetable:
    minutes_out: float
    minutes_back: float
    round_trip_min: float       # including breaks, until the same vehicle can leave again
    vehicles: int
    departures: int             # from the first stop, in one day
    km_per_day: float


class Pathfinders:
    """One pathfinder for each thing that modes run on, made when first needed."""

    def __init__(self, location: Location):
        self.location = location
        self._made = {}

    def __getitem__(self, runs_on: str):
        if runs_on not in self._made:
            self._made[runs_on] = PATHFINDERS[runs_on](self.location)
        return self._made[runs_on]


def trace(route: Route, network: Network, pathfinders: Pathfinders) -> Line:
    """Find the way along the whole route, in both directions."""
    mode = MODES[route.mode]
    detours = {(d.start, d.end): d.points for d in route.detours}
    pairs = [(start, end, detours.get((start, end), [])) for start, end in route.pairs()]
    # The way back visits everything in reverse, but finds its own way because of
    # one-way streets.
    reverse = [] if route.shape == LOOP else [(end, start, points[::-1]) for start, end, points in reversed(pairs)]
    return Line(route, mode, _one_way(pairs, network, mode, pathfinders), _one_way(reverse, network, mode, pathfinders))


def _one_way(pairs: list, network: Network, mode: Mode, pathfinders: Pathfinders) -> list[Leg]:
    if not pairs:
        return []
    finder = pathfinders[mode.runs_on]
    legs, arrived_by = [], None
    here = finder.positions(network.stop(pairs[0][0]).point)
    for start, end, detour in pairs:
        targets = [finder.positions(point, only_nearest=True) for point in detour]
        targets.append(finder.positions(network.stop(end).point))
        paths = []
        for target in targets:
            path = finder.find(here, target, mode, arrived_by)
            paths.append(path)
            here, arrived_by = [finder.ends_at(path)], path.pieces[-1]      # carry on from exactly there
        legs.append(Leg(start, end, paths))
    return legs


def make_timetable(line: Line) -> Timetable:
    """How long the route takes, and how many vehicles it needs.

    If a round trip takes 50 minutes and one leaves every 15, the first vehicle isn't
    back in time for the second, third or fourth departure. So it needs 50 / 15,
    rounded up, which is 4 vehicles.
    """
    def minutes(legs: list[Leg]) -> float:
        return sum(leg.seconds + line.mode.seconds_at_stop for leg in legs) / 60

    out, back = minutes(line.out), minutes(line.back)
    breaks = sum(max(line.mode.shortest_break_min, BREAK_SHARE * journey) for journey in (out, back) if journey > 0)
    round_trip = out + back + breaks
    route = line.route
    departures = (route.last - route.first) // route.every + 1 if line.out else 0
    metres = sum(leg.metres for leg in line.out + line.back)
    return Timetable(out, back, round_trip, math.ceil(round_trip / route.every) if line.out else 0,
                     departures, departures * metres / 1000)
