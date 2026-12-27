"""Work out the path and timetable of each route.

A route only says which stops to call at. This finds the way between them, using
whichever pathfinder suits the route's kind of transport.
"""
import math
from dataclasses import dataclass

from transit.location import Location
from transit.modes import MODES, Mode
from transit.network import LOOP, Network, Period, Route
from transit.road_paths import Pace, Path, RoadPaths
from transit.settings import make_rules
from transit.vehicles import VehicleType

# What a mode runs on -> the class that finds paths for it.
PATHFINDERS = {"roads": RoadPaths}


def break_after(minutes: float, rules) -> float:
    """How long the driver rests at the end of the line."""
    return max(rules.shortest_break, rules.break_share / 100 * minutes)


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
    vehicle: VehicleType
    out: list[Leg]
    back: list[Leg]
    timetable: "Timetable | None" = None


@dataclass
class Spell:
    """Part of the day when a route runs equally often."""
    start: int                  # minutes after midnight
    end: int
    every: int
    vehicles: int
    times: list[int]            # when each departure leaves the first stop


@dataclass
class Timetable:
    minutes_out: float
    minutes_back: float
    round_trip_min: float       # including breaks, until the same vehicle can leave again
    vehicles: int               # the most needed at any time
    departures: int             # from the first stop, in one day
    km_per_day: float
    spells: list[Spell]

    @property
    def times(self) -> list[int]:
        return [time for spell in self.spells for time in spell.times]


class Pathfinders:
    """One pathfinder for each thing that modes run on, made when first needed."""

    def __init__(self, location: Location):
        self.location = location
        self._made = {}

    def __getitem__(self, runs_on: str):
        if runs_on not in self._made:
            self._made[runs_on] = PATHFINDERS[runs_on](self.location)
        return self._made[runs_on]


def trace(route: Route, network: Network, pathfinders: Pathfinders, rules=make_rules()) -> Line:
    """Find the way along the whole route, in both directions."""
    vehicle = network.vehicle(route)
    mode = MODES[vehicle.mode]
    pace = Pace(vehicle.top_speed_kph, mode.share_of_limit * (rules.traffic if mode.in_traffic else 1))
    detours = {(d.start, d.end): d.points for d in route.detours}
    pairs = [(start, end, detours.get((start, end), [])) for start, end in route.pairs()]
    # The way back visits everything in reverse, but finds its own way because of
    # one-way streets.
    reverse = [] if route.shape == LOOP else [(end, start, points[::-1]) for start, end, points in reversed(pairs)]
    finder = pathfinders[mode.runs_on]
    line = Line(route, mode, vehicle, _one_way(pairs, network, pace, finder), _one_way(reverse, network, pace, finder))
    line.timetable = make_timetable(line, rules)
    return line


def _one_way(pairs: list, network: Network, pace: Pace, finder) -> list[Leg]:
    if not pairs:
        return []
    legs, arrived_by = [], None
    here = finder.positions(network.stop(pairs[0][0]).point)
    for start, end, detour in pairs:
        targets = [finder.positions(point, only_nearest=True) for point in detour]
        targets.append(finder.positions(network.stop(end).point))
        paths = []
        for target in targets:
            path = finder.find(here, target, pace, arrived_by)
            paths.append(path)
            here, arrived_by = [finder.ends_at(path)], path.pieces[-1]      # carry on from exactly there
        legs.append(Leg(start, end, paths))
    return legs


def make_timetable(line: Line, rules=make_rules()) -> Timetable:
    """How long the route takes, and how many vehicles it needs.

    If a round trip takes 50 minutes and one leaves every 15, the first vehicle isn't
    back in time for the second, third or fourth departure. So it needs 50 / 15,
    rounded up, which is 4 vehicles.
    """
    def minutes(legs: list[Leg]) -> float:
        return sum(leg.seconds + line.vehicle.seconds_at_stop for leg in legs) / 60

    out, back = minutes(line.out), minutes(line.back)
    breaks = sum(break_after(journey, rules) for journey in (out, back) if journey > 0)
    round_trip = out + back + breaks
    spells = _make_spells(line.route, round_trip) if line.out else []
    departures = sum(len(spell.times) for spell in spells)
    metres = sum(leg.metres for leg in line.out + line.back)
    return Timetable(out, back, round_trip, max((spell.vehicles for spell in spells), default=0),
                     departures, departures * metres / 1000, spells)


def _make_spells(route: Route, round_trip: float) -> list[Spell]:
    """Work out the departures in each part of the day.

    With a set number of buses, they are spread evenly round the route: 3 buses on a round
    trip of 65 minutes can leave every 65 / 3, rounded up, which is 22 minutes.
    """
    periods = route.periods or [Period(route.first, route.last, every=route.every)]
    spells = []
    for i, period in enumerate(periods):
        every = period.every or max(1, math.ceil(round_trip / period.buses))
        # The last departure is at the end time, unless another period starts then.
        goes_on = i + 1 < len(periods) and periods[i + 1].start == period.end
        times = list(range(period.start, period.end + (0 if goes_on else 1), every))
        spells.append(Spell(period.start, period.end, every, math.ceil(round_trip / every), times))
    return spells
