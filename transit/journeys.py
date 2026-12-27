"""Work out the best way to travel between any two stops, and who ends up on each bus.

Passengers aren't assumed to wait for one particular bus. If two routes both go their
way, they take whichever comes first, so they wait less. Working out which routes are
worth taking is a well-known method called "optimal strategies" (Spiess and Florian,
1989).

All the times here are how long a journey *feels*: a minute of waiting counts as two.
"""
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from transit import assumptions as guess
from transit.geometry import to_metres
from transit.lines import Line, break_after
from transit.network import LOOP
from transit.settings import make_rules

def metres_per_min(rules) -> float:
    """How far people get on foot, measured in a straight line."""
    return rules.walking_kph * 1000 / 60 / guess.DETOUR


@dataclass
class Service:
    """One direction of a route: the stops it calls at, in order."""
    line: int                       # position in the list of lines
    going_back: bool
    stops: list[int]                # positions in the list of stops
    ride_min: list[float]           # from each stop to the next; a loop has one more
    is_loop: bool
    break_min: float = 0            # how long a loop waits at its first stop

    def after(self, call: int) -> int | None:
        """The call after this one, or None at the end of the line."""
        if call + 1 < len(self.stops):
            return call + 1
        return 0 if self.is_loop else None

    def pause_before(self, call: int) -> float:
        """Minutes that people already on board wait before it leaves this call."""
        return self.break_min if call == 0 else 0


@dataclass
class Strategy:
    """What passengers do at each stop when they can use up to a number of vehicles.

    Every array has a column for each stop that people might be going to.
    """
    time: np.ndarray                    # [stop, destination] how long the rest of the journey feels
    shares: list[np.ndarray]            # for each stop: [call, destination] share who board there
    wait_min: np.ndarray                # [stop, destination] real minutes spent waiting
    gets_off: list[np.ndarray]          # for each service: [call, destination] true if they get off
    walks_to: np.ndarray                # [stop, destination] where they walk to before the next vehicle


@dataclass
class Loads:
    """How many people use each part of the network."""
    on_board: list[np.ndarray]          # for each service: people travelling from each call to the next
    boarding: np.ndarray                # for each stop
    getting_off: np.ndarray
    boarding_line: np.ndarray           # for each line
    waiting_min: float = 0              # total minutes, over everyone
    riding_min: float = 0


def make_services(lines: list[Line], stop_number: dict[str, int], rules=make_rules()) -> list[Service]:
    services = []
    for i, line in enumerate(lines):
        for legs, going_back in ((line.out, False), (line.back, True)):
            if legs:
                is_loop = line.route.shape == LOOP and legs[-1].end == legs[0].start
                calls = [legs[0].start] + [leg.end for leg in legs]
                services.append(Service(
                    i, going_back, [stop_number[s] for s in (calls[:-1] if is_loop else calls)],
                    [(leg.seconds + line.vehicle.seconds_at_stop) / 60 for leg in legs], is_loop,
                    break_after(sum(leg.seconds + line.vehicle.seconds_at_stop for leg in legs) / 60, rules) if is_loop else 0))
    return services


class Journeys:
    """Everything about travelling on a network while each route runs equally often."""

    def __init__(self, services: list[Service], departures: list[float], positions: np.ndarray, rules=make_rules()):
        """`departures` is how many times each service runs in one hour."""
        self.rules = rules
        self.services = services
        self.departures = departures
        self.count = len(positions)
        self.calls_at = defaultdict(list)           # stop -> (service, call) for each vehicle to board
        for s, service in enumerate(services):
            for call, stop in enumerate(service.stops):
                if departures[s] > 0 and service.after(call) is not None:
                    self.calls_at[stop].append((s, call))

        apart = np.linalg.norm(positions[:, None] - positions[None, :], axis=2) / metres_per_min(rules)
        self.change_walk = np.where(apart <= rules.longest_change, apart * rules.walking_feels, np.inf)

        # Work backwards. With no more vehicles, people must already be where they are
        # going. With one more, they can catch anything that leads to such a stop, and so on.
        time = np.full((self.count, self.count), np.inf)
        self.strategies = []
        for _ in range(int(rules.most_vehicles)):
            self.strategies.append(self._add_vehicle(time))
            time = self.strategies[-1].time

    @property
    def time(self) -> np.ndarray:
        """How long the best journey between each pair of stops feels.

        Boarding and then getting off at the same stop isn't a journey.
        """
        time = self.strategies[-1].time.copy()
        np.fill_diagonal(time, np.inf)
        return time

    def _add_vehicle(self, time_after: np.ndarray) -> Strategy:
        """`time_after` is how long the rest takes once people are off this vehicle."""
        time_after = time_after.copy()
        np.fill_diagonal(time_after, 0)         # unless this stop is where they were going
        # They may walk to another stop for the next one.
        after_walking = self.change_walk[:, :, None] + time_after[None, :, :]
        walks_to = after_walking.argmin(axis=1)
        time_after = np.take_along_axis(after_walking, walks_to[:, None, :], axis=1)[:, 0, :]

        # How long is left when pulling away from each call, found from the last call backwards.
        on_vehicle, gets_off = [], []
        for service in self.services:
            left = np.full((len(service.stops), self.count), np.inf)
            off = np.zeros((len(service.stops), self.count), dtype=bool)
            for call in list(range(len(service.stops)))[::-1] * (2 if service.is_loop else 1):
                following = service.after(call)
                if following is None:
                    continue
                stop = time_after[service.stops[following]]
                left[call] = service.ride_min[call] + np.minimum(stop, left[following] + service.pause_before(following))
            for call, stop in enumerate(service.stops):
                off[call] = time_after[stop] <= left[call] + service.pause_before(call)
            on_vehicle.append(left)
            gets_off.append(off)

        time = np.full((self.count, self.count), np.inf)
        wait_min = np.zeros((self.count, self.count))
        shares = [np.zeros((0, self.count))] * self.count
        for stop, calls in self.calls_at.items():
            options = np.array([on_vehicle[s][call] for s, call in calls]) + self.rules.boarding_feels
            per_minute = np.array([self.departures[s] / 60 for s, _ in calls])
            time[stop], shares[stop], wait_min[stop] = _choose_routes(
                options, per_minute, self.rules.waiting_feels, self.rules.longest_wait)
        return Strategy(time, shares, wait_min, gets_off, walks_to)

    def load(self, people: np.ndarray, lines: int) -> Loads:
        """Send people through the network. `people[a, b]` want to go from stop a to stop b."""
        loads = Loads([np.zeros(len(service.stops)) for service in self.services],
                      np.zeros(self.count), np.zeros(self.count), np.zeros(lines))
        everywhere = np.arange(self.count)
        for strategy in reversed(self.strategies):
            boarding = [np.zeros((len(service.stops), self.count)) for service in self.services]
            for stop, calls in self.calls_at.items():
                if not people[stop].any():
                    continue
                for (s, call), share in zip(calls, strategy.shares[stop]):
                    boarding[s][call] = people[stop] * share
                loads.boarding[stop] += people[stop].sum()
                loads.waiting_min += (people[stop] * strategy.wait_min[stop]).sum()

            people = np.zeros((self.count, self.count))
            for s, service in enumerate(self.services):
                if not boarding[s].any():
                    continue
                loads.boarding_line[service.line] += boarding[s].sum()
                on_board = np.zeros(self.count)
                # A loop goes round twice, so that people can ride past its first stop.
                for lap in range(2 if service.is_loop else 1):
                    for call, stop in enumerate(service.stops):
                        leaving = np.where(strategy.gets_off[s][call], on_board, 0)
                        loads.getting_off[stop] += leaving.sum()
                        leaving = leaving.copy()
                        leaving[stop] = 0           # these people have finished
                        people[strategy.walks_to[stop], everywhere] += leaving
                        on_board = on_board - np.where(strategy.gets_off[s][call], on_board, 0)
                        loads.riding_min += on_board.sum() * service.pause_before(call)
                        if lap == 0:
                            on_board = on_board + boarding[s][call]
                        if service.after(call) is not None:
                            loads.on_board[s][call] += on_board.sum()
                            loads.riding_min += on_board.sum() * service.ride_min[call]
            np.fill_diagonal(people, 0)         # these people walked to where they were going
        return loads


def _choose_routes(options: np.ndarray, per_minute: np.ndarray,
                   waiting_feels: float = guess.WAITING_FEELS,
                   longest_wait: float = guess.LONGEST_WAIT_MIN) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Decide which routes are worth taking at one stop, for each destination.

    options[route, destination] is how long the journey feels once on board. Start with
    the best route and keep adding the next best for as long as that helps: catching a
    slightly slower bus is worth it if it means waiting less.

    Returns the time each journey feels, the share of people who catch each route, and
    the real waiting time.
    """
    order = np.argsort(options, axis=0)
    columns = np.arange(options.shape[1])
    longest = longest_wait * waiting_feels
    best = np.full(options.shape[1], np.inf)
    total_rate, weighted = np.zeros(options.shape[1]), np.zeros(options.shape[1])
    taken = np.zeros(options.shape, dtype=bool)
    for route in order:
        time, rate = options[route, columns], per_minute[route]
        helps = time < best
        taken[route, columns] = helps
        total_rate = np.where(helps, total_rate + rate, total_rate)
        weighted = np.where(helps, weighted + rate * np.where(helps, time, 0), weighted)
        # Turning up at random, the average wait is half the gap between departures.
        with np.errstate(divide="ignore", invalid="ignore"):
            wait = np.minimum(0.5 / total_rate * waiting_feels, longest)
            best = np.where(helps, wait + weighted / total_rate, best)
    rates = taken * per_minute[:, None]
    total = rates.sum(axis=0)
    shares = np.divide(rates, total, out=np.zeros_like(rates), where=total > 0)
    wait_min = np.where(total > 0, np.minimum(0.5 / np.where(total > 0, total, 1), longest_wait), 0)
    return best, shares, wait_min


# ---------------------------------------------------------------- walking to and from stops

@dataclass
class DoorToDoor:
    """The best journey between every pair of zones."""
    time: np.ndarray                # [from, to] how long it feels, infinite if there isn't one
    first_stop: np.ndarray          # [from, to] where people board
    last_stop: np.ndarray           # [from, to] where people get off
    walking_min: np.ndarray         # [from, to] real minutes on foot at the two ends


@dataclass
class Access:
    """Which stops can be walked to from each zone."""
    minutes: np.ndarray                                 # [zone, stop]
    longest_walk: float = guess.LONGEST_WALK_MIN
    nearby: list[np.ndarray] = field(default_factory=list)

    def __post_init__(self):
        self.nearby = [np.flatnonzero(row <= self.longest_walk) for row in self.minutes]


def walk_to_stops(places: list, stops: np.ndarray, centre, rules=make_rules()) -> Access:
    """`places` can be anything with a lat and lon."""
    positions = np.array([to_metres((p.lat, p.lon), centre) for p in places]).reshape(-1, 2)
    return Access(np.linalg.norm(positions[:, None] - stops[None, :], axis=2) / metres_per_min(rules), rules.longest_walk)


def door_to_door(access: Access, time: np.ndarray, walking_feels: float = guess.WALKING_FEELS) -> DoorToDoor:
    """Add the walk at each end, choosing the best pair of stops for every journey."""
    zones, stops = access.minutes.shape
    feels = access.minutes * walking_feels

    # The best stop to start from, for each zone and final stop.
    to_stop = np.full((zones, stops), np.inf)
    start = np.zeros((zones, stops), dtype=int)
    for zone, near in enumerate(access.nearby):
        if len(near):
            options = feels[zone, near][:, None] + time[near]
            best = options.argmin(axis=0)
            to_stop[zone], start[zone] = options[best, np.arange(stops)], near[best]

    # Then the best stop to finish at, for each pair of zones.
    total = np.full((zones, zones), np.inf)
    last = np.zeros((zones, zones), dtype=int)
    for zone, near in enumerate(access.nearby):
        if len(near):
            options = to_stop[:, near] + feels[zone, near]
            best = options.argmin(axis=1)
            total[:, zone], last[:, zone] = options[np.arange(zones), best], near[best]
    rows = np.arange(zones)[:, None]
    first = start[rows, last]
    walking = access.minutes[rows, first] + access.minutes[np.arange(zones)[None, :], last]
    return DoorToDoor(total, first, last, walking)
