"""Work out the path and timetable of each route.

A route only says which stops to call at. This finds the way between them, using
whichever pathfinder suits the route's kind of transport.
"""
import math
from collections import OrderedDict
from dataclasses import dataclass, replace
from functools import cached_property

from transit.location import Location
from transit.modes import MODES, Mode
from transit.network import LOOP, Network, Route, Shift
from transit.road_paths import Pace, Path, RoadPaths
from transit.settings import make_rules
from transit.tracks import Buildings, NoWay, TrackPaths
from transit.vehicles import VehicleType

# What a mode runs on -> the class that finds paths for it. Tracks are different, because they
# belong to a network and not to a location. See Pathfinders.on.
PATHFINDERS = {"roads": RoadPaths}
VERSIONS_REMEMBERED = 6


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
    """One type of vehicle on a route, with its path filled in. `back` is empty for a loop.

    A route that uses two types has two lines.
    """
    route: Route
    mode: Mode
    vehicle: VehicleType
    out: list[Leg]
    back: list[Leg]
    finder: "RoadPaths | TrackPaths"
    timetable: "Timetable | None" = None
    problem: str = ""           # why there is no way along it, if there isn't

    @property
    def id(self) -> str:
        return f"{self.route.id}:{self.vehicle.id}"


@dataclass
class Spell:
    """A Shift with its departures worked out."""
    shift: int                  # position in the route's list of shifts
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
        return [time for time, _ in self.departing]

    @property
    def departing(self) -> list[tuple[int, int]]:
        """Every departure in order, and how many vehicles can be in use then."""
        found = []
        for spell in self.spells:
            for time in spell.times:
                others = sum(other.vehicles for other in self.spells if other is not spell and other.start <= time < other.end)
                found.append((time, spell.vehicles + others))
        return sorted(found)


class Pathfinders:
    """One pathfinder for each thing that modes run on, made when first needed."""

    def __init__(self, location: Location):
        self.location = location
        self._made = {}
        self._tracks: OrderedDict = OrderedDict()       # for the last few versions of each network's tracks

    def __getitem__(self, runs_on: str):
        if runs_on not in self._made:
            self._made[runs_on] = PATHFINDERS[runs_on](self.location)
        return self._made[runs_on]

    @cached_property
    def streets(self) -> RoadPaths:
        """The roads for laying tracks in. Tracks go both ways, even in a one-way street."""
        return RoadPaths(replace(self.location, roads=[replace(road, one_way=False) for road in self.location.roads]))

    @cached_property
    def buildings(self) -> Buildings:
        return Buildings(self.location)

    def tracks(self, network: Network) -> TrackPaths:
        key = repr((network.tracks, [stop for stop in network.stops if stop.station or network.tracks]))
        if key not in self._tracks:
            self._tracks[key] = TrackPaths(network, self.buildings, self.streets)
            if len(self._tracks) > VERSIONS_REMEMBERED:
                self._tracks.popitem(last=False)
        return self._tracks[key]

    def on(self, mode: Mode, network: Network):
        return self.tracks(network).for_mode(mode) if mode.runs_on == "tracks" else self[mode.runs_on]


def trace_network(network: Network, pathfinders: Pathfinders, rules=make_rules()) -> list[Line]:
    return [line for route in network.routes for line in trace(route, network, pathfinders, rules)]


def trace(route: Route, network: Network, pathfinders: Pathfinders, rules=make_rules()) -> list[Line]:
    """Find the way along the whole route in both directions, for each type of vehicle it uses."""
    lines = []
    for vehicle_id in dict.fromkeys(shift.vehicle for shift in route.shifts):       # each type once, in order
        vehicle = network.vehicle(vehicle_id)
        mode = MODES[vehicle.mode]
        pace = Pace(vehicle.top_speed_kph, mode.share_of_limit * (rules.traffic if mode.in_traffic else 1))
        detours = {(d.start, d.end): d.points for d in route.detours}
        pairs = [(start, end, detours.get((start, end), [])) for start, end in route.pairs()]
        # The way back visits everything in reverse, but finds its own way because of
        # one-way streets.
        reverse = [] if route.shape == LOOP else [(end, start, points[::-1]) for start, end, points in reversed(pairs)]
        finder, problem = pathfinders.on(mode, network), ""
        try:
            out, back = _one_way(pairs, network, pace, finder), _one_way(reverse, network, pace, finder)
        except NoWay as reason:
            out, back, problem = [], [], str(reason)
        lines.append(Line(route, mode, vehicle, out, back, finder, problem=problem))
    make_timetables(lines, rules)
    return lines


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


def make_timetables(lines: list[Line], rules=make_rules()) -> None:
    """Work out when each of a route's lines leaves, and how many vehicles it needs.

    If a round trip takes 50 minutes and one leaves every 15, the first vehicle isn't
    back in time for the second, third or fourth departure. So it needs 50 / 15,
    rounded up, which is 4 vehicles.
    """
    for line in lines:
        def minutes(legs: list[Leg]) -> float:
            return sum(leg.seconds + line.vehicle.seconds_at_stop for leg in legs) / 60

        out, back = minutes(line.out), minutes(line.back)
        breaks = sum(break_after(journey, rules) for journey in (out, back) if journey > 0)
        line.timetable = Timetable(out, back, out + back + breaks, 0, 0, 0, [])

    _add_spells(lines)
    for line in lines:
        timetable = line.timetable
        timetable.vehicles = max((vehicles for _, vehicles in timetable.departing), default=0)
        timetable.departures = len(timetable.times)
        timetable.km_per_day = timetable.departures * sum(leg.metres for leg in line.out + line.back) / 1000


def _add_spells(lines: list[Line]) -> None:
    """Work out the departures of each shift.

    With a set number of vehicles, they are spread evenly round the route: 3 on a round trip
    of 65 minutes can leave every 65 / 3, rounded up, which is 22 minutes.
    """
    route, by_type = lines[0].route if lines else None, {line.vehicle.id: line for line in lines}
    if not lines or not lines[0].out:
        return
    leaving = []                # every departure on the route so far
    # Longer shifts first, so that extra vehicles fit in around the usual ones.
    for i, shift in sorted(enumerate(route.shifts), key=lambda item: item[1].start - item[1].end):
        timetable = by_type[shift.vehicle].timetable
        every = shift.every or max(1, math.ceil(timetable.round_trip_min / shift.count))
        # The last departure is at the end time, unless another shift takes over then.
        goes_on = any(other.vehicle == shift.vehicle and other.start == shift.end for other in route.shifts if other is not shift)
        end = shift.end + (0 if goes_on else 1)
        first = shift.start + _best_delay(shift, every, leaving)
        times = list(range(first, end, every)) or [shift.start]
        leaving += times
        timetable.spells.append(Spell(i, shift.start, shift.end, every, math.ceil(timetable.round_trip_min / every), times))
    for line in lines:
        line.timetable.spells.sort(key=lambda spell: spell.shift)


def _best_delay(shift: Shift, every: int, leaving: list[int]) -> int:
    """How many minutes extra vehicles should hold back, to leave in the gaps between the others.

    Two buses leaving together are hardly better than one.
    """
    others = sorted({time for time in leaving if shift.start <= time < shift.end})
    if not others:
        return 0
    usual_gap = min((after - before for before, after in zip(others, others[1:])), default=every)

    def smallest_gap(delay: int) -> int:
        return min(abs(time - other) for time in range(shift.start + delay, shift.end + 1, every) for other in others)
    possible = range(min(every, usual_gap, shift.end - shift.start + 1))
    return max(possible, key=lambda delay: (smallest_gap(delay), -delay))
