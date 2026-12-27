"""A network made ready for the live world: its timetable, and who turns up for it.

Whenever somebody edits the network, a new LivePlan is made. Vehicles that already set off
keep the plan they started with until they finish.
"""
from bisect import bisect_right
from collections import OrderedDict
from dataclasses import dataclass

import numpy as np

from transit import assumptions as guess
from transit.calendar import Calendar
from transit.day_types import LEISURE_TRIPS, SHOPPING
from transit.demand import Demand
from transit.event_travel import EventTravel
from transit.lines import Leg, Line, Pathfinders, break_after
from transit.network import Network
from transit.passengers import Forecast, departures_in_hour

DAY = 24 * 60 * 60      # all times here are in seconds
MOST_CROWDS, MOST_CHOICES = 24 * 6, 3       # how many to remember. Choices take a lot of memory


@dataclass
class Trip:
    """One direction of a route, from its first call to its last."""
    line: Line
    going_back: bool
    service: int                # position in the forecast's list of services
    stops: list[str]            # ids. The last call of a loop is its first stop again
    legs: list[Leg]
    sets_off: float             # seconds after the route's departure time that this starts

    def __post_init__(self):
        self.shapes: dict[int, int] = {}        # call -> number of the shape of the next leg, see World
        at_stop = self.line.vehicle.seconds_at_stop
        self.planned = [0.0]    # when it should leave each call, in seconds from its start
        for leg in self.legs:
            self.planned.append(self.planned[-1] + leg.seconds + at_stop)

    @property
    def key(self) -> tuple[str, bool]:
        return self.line.id, self.going_back


@dataclass
class Schedule:
    """One line's timetable. Times are in seconds after midnight."""
    line: Line
    out: Trip
    back: Trip | None
    departures: list[float]
    vehicles: list[int]         # how many can be in use when each of those leaves
    round_trip: float           # until the same vehicle can leave again

    def next_departure(self, after: float) -> float | None:
        """The first departure later than `after`, on any day."""
        found = self._find_next(after)
        return found and found[0]

    def vehicles_for_next(self, after: float) -> int:
        """How many vehicles the line can use around its next departure."""
        found = self._find_next(after)
        return found[1] if found else 0

    def _find_next(self, after: float) -> tuple[float, int] | None:
        # The last departures of one day can be after midnight, so start with the day before.
        day = max(0, int(after // DAY) - 1)
        for midnight in (day * DAY, (day + 1) * DAY, (day + 2) * DAY):
            i = bisect_right(self.departures, after - midnight)
            if i < len(self.departures):
                return midnight + self.departures[i], self.vehicles[i]
        return None

    def next_call(self, trip: Trip, call: int, after: float) -> float | None:
        """When a vehicle should next leave one of a trip's calls."""
        offset = trip.sets_off + trip.planned[call]
        departure = self.next_departure(after - offset - 0.001)
        return None if departure is None else departure + offset


class LivePlan:
    def __init__(self, network: Network, lines: list[Line], demand: Demand, pathfinders: Pathfinders, rules,
                 calendar: Calendar | None = None):
        self.network, self.rules, self.pathfinders = network, rules, pathfinders
        self.calendar = calendar or Calendar()
        self.forecast = Forecast(demand, network, lines, pathfinders.location, rules)
        self.number = {stop.id: i for i, stop in enumerate(network.stops)}
        self.stop_ids = [stop.id for stop in network.stops]
        self.schedules: dict[str, Schedule] = {}       # for each line
        self.trips: list[Trip] = []             # in the same order as the forecast's services
        for line in lines:
            if line.out:
                self._add_line(line)
        self._crowds: OrderedDict = OrderedDict()
        self._choices: OrderedDict = OrderedDict()
        self._events: dict[str, EventTravel] = {}

    def _add_line(self, line: Line) -> None:
        timetable, round_trip = line.timetable, line.timetable.round_trip_min * 60
        out = Trip(line, False, len(self.trips), [line.out[0].start] + [leg.end for leg in line.out], line.out, 0)
        self.trips.append(out)
        back = None
        if line.back:
            wait = break_after(timetable.minutes_out, self.rules) * 60
            back = Trip(line, True, len(self.trips), [line.back[0].start] + [leg.end for leg in line.back], line.back,
                        out.planned[-1] + wait)
            self.trips.append(back)
        self.schedules[line.id] = Schedule(
            line, out, back, [time * 60 for time, _ in timetable.departing],
            [vehicles for _, vehicles in timetable.departing], round_trip)

    def choices(self, hour: int):
        """How people would travel in an hour, or None if nothing sets off."""
        # Hours with the same timetable and fares are the same.
        key = hour in guess.PEAK_HOURS, *(departures_in_hour(line, hour) for line in self.forecast.lines)
        return _remember(self._choices, key, MOST_CHOICES, lambda: self.forecast.choices(hour))

    def crowd(self, time: float) -> "Crowd | None":
        """The people who want to travel in the hour around a time, or None if nothing sets off."""
        hour, day = int(time // 3600) % 24, int(time // DAY) + 1
        kind, kept = self.calendar.kind_of(day), self._share_kept(day, hour)
        key = hour, kind.weekend_hours, tuple(kind.factors.values()), round(kept, 4)

        def make():
            choices = self.choices(hour)
            return Crowd(self, hour, choices, kind, kept) if choices else None
        return _remember(self._crowds, key, MOST_CROWDS, make)

    def event_travel(self, event) -> EventTravel:
        if event.id not in self._events:
            self._events[event.id] = EventTravel(event, self)
        return self._events[event.id]

    def _share_kept(self, day: int, hour: int) -> float:
        """The share of shopping and leisure trips that happen in spite of the events."""
        kept, kind = 1.0, self.calendar.kind_of(day)
        for event in self.calendar.events_on(day):
            hours = range((event.start - event.arrive_over) // 60, (event.end - 1) // 60 + 1)
            if hour not in hours:
                continue
            usual = 0
            for purpose in self.forecast.demand.day.purposes:
                if purpose.id in (SHOPPING, LEISURE_TRIPS):
                    leaving, returning = kind.hours(purpose)
                    during = sum(leaving[h] + returning[h] for h in hours if 0 <= h < 24)
                    usual += self.forecast.demand.outings[purpose.id].sum() * kind.factors[purpose.id] / 100 * during
            # Everyone who goes to the event instead leaves out two trips, there and back.
            if usual > 0:
                kept *= max(0, 1 - 2 * event.locals * event.diverted / 100 / usual)
        return kept


def _remember(cache: OrderedDict, key, most: int, make):
    """Look something up, or make it and forget the oldest if there are too many."""
    if key not in cache:
        cache[key] = make()
        if len(cache) > most:
            cache.popitem(last=False)
    return cache[key]


class Crowd:
    """The people who want to travel in one hour of the day, and which vehicles suit them."""

    def __init__(self, plan: LivePlan, hour: int, choices, kind, kept: float):
        self.plan, self.journeys = plan, choices.journeys
        by_fare = {}
        for _, fare, people in plan.forecast.travellers(hour, choices, kind, kept):
            by_fare[fare] = by_fare.get(fare, 0) + people
        starts, ends, fares, people = [], [], [], []
        for fare, wanted in by_fare.items():
            between = plan.forecast.between_stops(wanted, choices)
            start, end = np.nonzero(between)
            starts.append(start)
            ends.append(end)
            fares.append(np.full(len(start), fare))
            people.append(between[start, end])
        self.starts, self.ends, self.fares = (np.concatenate(parts) if parts else np.array([], int) for parts in (starts, ends, fares))
        self._running_total = np.cumsum(np.concatenate(people)) if people else np.array([])
        self.per_hour = float(self._running_total[-1]) if len(self._running_total) else 0.0
        self._suitable = {}

    def pick(self, count: int, rng: np.random.Generator) -> list[tuple[str, str, float]]:
        """Choose people at random, as (first stop, last stop, fare)."""
        chosen = np.searchsorted(self._running_total, rng.random(count) * self.per_hour, side="right")
        names = self.plan.stop_ids
        return [(names[self.starts[i]], names[self.ends[i]], float(self.fares[i])) for i in chosen]

    def suitable(self, stop: str, destination: str, vehicles: int) -> dict[tuple, int]:
        """What somebody would board at a stop if they can use up to `vehicles` more.

        Returns {(line id, going back, call): how many legs they would stay on for}.
        """
        key = stop, destination, vehicles
        if key not in self._suitable:
            self._suitable[key] = self._find_suitable(*key)
        return self._suitable[key]

    def _find_suitable(self, stop: str, destination: str, vehicles: int) -> dict[tuple, int]:
        here, there = self.plan.number[stop], self.plan.number[destination]
        strategy = self.journeys.strategies[vehicles - 1]
        found = {}
        for (s, call), share in zip(self.journeys.calls_at.get(here, []), strategy.shares[here]):
            if share[there] > 0:
                found[(*self.plan.trips[s].key, call)] = self._legs_to_ride(s, call, there, strategy)
        return found

    def _legs_to_ride(self, s: int, call: int, there: int, strategy) -> int:
        service, legs = self.journeys.services[s], 0
        while True:
            call, legs = service.after(call), legs + 1
            if strategy.gets_off[s][call][there] or service.after(call) is None or legs >= 2 * len(service.stops):
                return legs

    def walks_to(self, stop: str, destination: str, vehicles: int) -> tuple[str, float]:
        """After getting off, the stop they go to next and how many seconds the walk takes."""
        here, there = self.plan.number[stop], self.plan.number[destination]
        target = int(self.journeys.strategies[vehicles - 1].walks_to[here, there])
        minutes = self.journeys.change_walk[here, target] / self.plan.rules.walking_feels
        return self.plan.stop_ids[target], float(minutes) * 60

    def wants(self, suitable: dict[tuple, int]) -> str:
        """The routes somebody is waiting for, such as "r1" or "r1,r3" if either will do."""
        return ",".join(sorted({self.plan.schedules[line].line.route.id for line, _, _ in suitable}))

    def time_to_leave(self, stop: str, destination: str, vehicles: int, now: float, rng) -> float | None:
        """When somebody ready at `now` gets to the stop, or None if nothing is coming.

        If it is a long wait, they look up the time and arrive shortly before it leaves.
        """
        calls = (self.plan.schedules[line].next_call(self._trip(line, back), call, now)
                 for line, back, call in self.suitable(stop, destination, vehicles))
        soonest = min((time for time in calls if time is not None), default=None)
        longest = 2 * self.plan.rules.longest_wait * 60        # so that the average is longest_wait
        if soonest is None or soonest - now > DAY / 6:
            return None
        return now if soonest - now <= longest else soonest - rng.random() * longest

    def _trip(self, line: str, going_back: bool) -> Trip:
        schedule = self.plan.schedules[line]
        return schedule.back if going_back else schedule.out
