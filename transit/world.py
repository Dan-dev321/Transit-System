"""The live world: a clock that keeps running, with vehicles and passengers moving about.

The world jumps from one event to the next: a vehicle reaches a stop, somebody arrives at
one, a departure is due. Events wait in a queue in order of time. `advance` deals with every
event up to a new time, and most events add later ones. There is no fixed step, so nothing
is missed however fast the clock runs.

The network can change at any moment, using `change_plan`. Vehicles already out finish their
round trip on the old version, and the next departure uses the new one.

While it runs, the world keeps a Film of what happened for the page to play back.
"""
import heapq
import itertools
from collections import Counter
from dataclasses import asdict, dataclass, field

import numpy as np

from transit.live_plan import DAY, Crowd, LivePlan, Schedule, Trip
from transit.network_report import leg_points
from transit.passengers import fixed_cost

MINUTE, HOUR = 60, 3600
OPENS_AT = 7 * HOUR             # the time on day 1 when a new world is first shown
SHORTEST_TURN = 60              # how quickly a late vehicle can set off again
QUICK_BOARDERS = 5              # the usual stopping time is long enough for this many people at each door
LONGEST_REST = HOUR             # vehicles with nothing to do for longer than this go home
DAYS_REMEMBERED = 60
EVENTS_REMEMBERED = 20


@dataclass(eq=False)
class Passenger:
    destination: str            # stop id
    fare: float
    vehicles_left: int          # how many more they would use
    crowd: Crowd | None = None                  # who they were travelling with when they last decided
    suitable: dict = field(default_factory=dict)    # what they would board here, see Crowd
    wants: str = ""             # the routes among those
    waiting_since: float = 0
    turned_away: int = 0        # vehicles that were too full
    has_paid: bool = False
    legs_left: int = 0          # until they get off
    event: "EventReport | None" = None      # if they are travelling because of one
    going_home: bool = False


@dataclass(eq=False)
class Vehicle:
    id: int
    trip: Trip
    plan: LivePlan
    begins: float = 0           # when this trip should have started
    call: int = 0               # the last call it reached
    on_board: list[Passenger] = field(default_factory=list)
    got_off: int = 0            # at the current call
    paid_until: float = 0       # the driver has been paid up to here
    hop: dict | None = None     # its latest movement, as sent to the page

    @property
    def line(self) -> str:
        return self.trip.line.id

    @property
    def route(self) -> str:
        return self.trip.line.route.id


@dataclass
class Totals:
    """What has happened in one day."""
    day: int
    journeys: int = 0
    income: float = 0
    cost: float = 0
    turned_away: int = 0        # times somebody couldn't fit on
    gave_up: int = 0
    cancelled: int = 0
    kind: str = ""              # such as Saturday, or Bank holiday
    waited: float = 0           # seconds, over everyone who got on
    boardings: int = 0
    by_route: dict[str, int] = field(default_factory=dict)          # boardings
    turned_away_at: dict[str, int] = field(default_factory=dict)    # for each stop


@dataclass
class EventReport:
    """How well the network coped with one event."""
    id: str
    name: str
    day: int
    starts_at: float                # seconds since the start of day 1
    ends_at: float
    all_left_at: float              # when the last people leave the event
    people: int
    came: int = 0                   # by public transport
    went_home: int = 0
    turned_away: int = 0            # times somebody couldn't fit on
    turned_away_at: dict[str, int] = field(default_factory=dict)
    missed_it: int = 0              # gave up on the way there
    gave_up_home: int = 0           # and on the way back
    stranded: int = 0               # wanted a ride home when nothing was running
    longest_queue: int = 0
    longest_queue_at: str | None = None
    still_waiting: int = 0          # to go home
    last_home_at: float = 0
    cleared_min: float | None = None    # minutes from the end until the last person got on
    is_over: bool = False


@dataclass
class Film:
    """What has happened since the page last asked."""
    hops: list = field(default_factory=list)        # vehicles leaving one stop for the next
    gone: list = field(default_factory=list)        # (time, vehicle) finished for now
    queues: list = field(default_factory=list)      # (time, stop, routes wanted, people)
    rests: list = field(default_factory=list)       # (time, vehicle, when it leaves again, people on board)
    turned_away: list = field(default_factory=list)     # (time, stop, people)


class World:
    def __init__(self, plan: LivePlan, seed: int | None = None, saved: dict | None = None):
        self.plan, self.rng = plan, np.random.default_rng(seed)
        self.events, self._order = [], itertools.count()
        self.queues: dict[str, list[Passenger]] = {}    # stop -> people, in order of arrival
        self.wanted: dict[str, Counter] = {}            # stop -> how many want each set of routes
        self.vehicles: dict[int, Vehicle] = {}
        self.resting: dict[str, list[Vehicle]] = {}     # line -> vehicles ready to go again
        self.overdue: dict[str, float] = {}             # line -> a departure with no vehicle yet
        self.most_out: dict[str, int] = {}              # vehicle type -> most in use at once today
        self.film = Film()
        self.shapes: list[tuple] = []                   # every stretch of road driven along so far
        self._numbers: dict[tuple, int] = {}
        self._vehicle_ids = itertools.count(1)

        # A saved world only remembers its totals, so run the last two hours again to put
        # vehicles and passengers back in place.
        opens = saved["clock"] if saved else OPENS_AT
        self.clock = float(max(0, opens - 2 * HOUR if saved else 0))
        self.today = self._new_day()
        self.days: list[Totals] = []
        self.reports: list[EventReport] = []
        self._pay_fixed_cost()
        self._start_plan()
        self._add(self.clock, self._people_set_off)
        self._add(self.day * DAY, self._end_day)
        self.advance(opens)
        if saved:
            self.today = Totals(**saved["today"])
            self.days = [Totals(**totals) for totals in saved["days"]]
            # An event that is still going has just been run again, so keep the new report.
            running = [report for report in self.reports if not report.is_over]
            self.reports = [report for report in (EventReport(**old) for old in saved.get("reports", []))
                            if (report.id, report.day) not in {(new.id, new.day) for new in running}] + running
        self.film = Film()

    @property
    def day(self) -> int:
        return int(self.clock // DAY) + 1

    def to_save(self) -> dict:
        return {"clock": self.clock, "today": asdict(self.today), "days": [asdict(totals) for totals in self.days],
                "reports": [asdict(report) for report in self.reports]}

    # ------------------------------------------------ the clock

    def advance(self, until: float) -> None:
        while self.events and self.events[0][0] <= until:
            time, _, action, details = heapq.heappop(self.events)
            self.clock = max(self.clock, time)
            action(*details)
        self.clock = max(self.clock, until)

    def _add(self, time: float, action, *details) -> None:
        heapq.heappush(self.events, (time, next(self._order), action, details))

    def _end_day(self) -> None:
        self.days = [*self.days, self.today][-DAYS_REMEMBERED:]
        self.today = self._new_day()
        self.most_out = {}
        self._pay_fixed_cost()
        self._add(self.day * DAY, self._end_day)

    def _new_day(self) -> Totals:
        return Totals(self.day, kind=self.plan.calendar.kind_of(self.day).name)

    def _pay_fixed_cost(self) -> None:
        self.today.cost += fixed_cost(self.plan.network, self.plan.rules)

    # ------------------------------------------------ changing the network

    def change_plan(self, plan: LivePlan) -> None:
        self.plan = plan
        self.today.kind = plan.calendar.kind_of(self.day).name
        self.overdue = {}
        for vehicle in [v for resting in self.resting.values() for v in resting]:
            if not self._fits(vehicle):
                self._leave(vehicle)
        waiting, self.queues = self.queues, {}
        for stop, people in waiting.items():
            self._set_queue(stop, [])       # so the page forgets stops that have gone
            for person in people:
                self._decide_again(person, stop)
        self._start_plan()

    def _start_plan(self) -> None:
        for schedule in self.plan.schedules.values():
            self._plan_departure(schedule, self.clock)

    def _fits(self, vehicle: Vehicle) -> bool:
        """Whether a vehicle that has finished could be used for its line as it is now."""
        schedule = self.plan.schedules.get(vehicle.line)
        return bool(schedule) and (schedule.line.vehicle == vehicle.trip.line.vehicle
                                   and schedule.out.stops[0] == vehicle.trip.stops[-1])

    def _could_serve(self, vehicle: Vehicle) -> bool:
        """Whether a vehicle on the road can go on being used for its line as it is now."""
        schedule = self.plan.schedules[vehicle.line]
        return schedule.line.vehicle == vehicle.trip.line.vehicle and schedule.out.stops[0] == vehicle.plan.schedules[vehicle.line].out.stops[0]

    # ------------------------------------------------ vehicles

    def _plan_departure(self, schedule: Schedule, after: float) -> None:
        time = schedule.next_departure(after)
        if time is not None:
            self._add(time, self._departure_due, self.plan, schedule, time)

    def _departure_due(self, plan: LivePlan, schedule: Schedule, time: float) -> None:
        if plan is not self.plan:
            return                              # the network was changed since
        self._plan_departure(schedule, time)
        line = schedule.line.id
        if line in self.overdue:
            self.today.cancelled += 1           # the one before still hasn't left
        self.overdue[line] = time
        resting = self.resting.get(line)
        in_use = [vehicle for vehicle in self.vehicles.values() if vehicle.line == line and self._could_serve(vehicle)]
        if resting:
            self._start_round(resting.pop(0))
        elif len(in_use) < schedule.vehicles_for_next(time - 1):
            self._start_round(self._new_vehicle(schedule))
        # Otherwise the next one to finish will take it, late.

    def _new_vehicle(self, schedule: Schedule) -> Vehicle:
        vehicle = Vehicle(next(self._vehicle_ids), schedule.out, self.plan, paid_until=self.clock)
        self.vehicles[vehicle.id] = vehicle
        # Each vehicle needed today is paid for once.
        kind = schedule.line.vehicle
        out = sum(1 for other in self.vehicles.values() if other.trip.line.vehicle.id == kind.id)
        if out > self.most_out.get(kind.id, 0):
            self.most_out[kind.id] = out
            self.today.cost += kind.cost_per_day
        return vehicle

    def _start_round(self, vehicle: Vehicle) -> None:
        schedule = self.plan.schedules[vehicle.line]
        if vehicle.plan is not self.plan:
            self._everyone_off(vehicle)         # the route may go somewhere else now
        vehicle.plan = self.plan
        vehicle.paid_until = self.clock
        self._start_trip(vehicle, schedule.out, self.overdue.pop(vehicle.line))

    def _start_trip(self, vehicle: Vehicle, trip: Trip, begins: float) -> None:
        vehicle.trip, vehicle.begins, vehicle.call, vehicle.got_off = trip, begins, 0, 0
        self._add(max(begins, self.clock), self._pull_away, vehicle)

    def _pull_away(self, vehicle: Vehicle) -> None:
        """Let people on, then set off for the next stop."""
        trip, call = vehicle.trip, vehicle.call
        boarded = self._board(vehicle, trip.stops[call])
        slow = self.plan.rules.boarding_seconds * max(0, (boarded + vehicle.got_off) / trip.line.vehicle.doors - QUICK_BOARDERS)
        leaves, leg = self.clock + slow, trip.legs[call]
        arrives = leaves + leg.seconds
        kind = trip.line.vehicle
        self.today.cost += leg.metres / 1000 * kind.cost_per_km(self.plan.rules)
        vehicle.hop = {
            "vehicle": vehicle.id, "route": vehicle.route, "name": trip.line.route.name, "color": trip.line.route.color,
            "kind": kind.name, "mode": kind.mode, "under": self._is_under(trip, call),
            "to_end": call + 1 == len(trip.legs) and trip.stops[0] != trip.stops[-1], "capacity": kind.capacity, "on_board": len(vehicle.on_board),
            "staying_on": sum(1 for person in vehicle.on_board if person.legs_left > 1), "shape": self._shape_number(vehicle),
            "to": trip.stops[call + 1], "leaves": leaves, "arrives": arrives,
            "late": max(0, self.clock - vehicle.begins - trip.planned[call]),
        }
        self.film.hops.append(vehicle.hop)
        self._add(arrives, self._arrive, vehicle)

    def _arrive(self, vehicle: Vehicle) -> None:
        vehicle.call += 1
        self._pay_driver(vehicle)
        trip, stop = vehicle.trip, vehicle.trip.stops[vehicle.call]
        at_end = vehicle.call == len(trip.legs)
        leaving, staying = [], []
        for person in vehicle.on_board:
            person.legs_left -= 1
            (leaving if person.legs_left <= 0 else staying).append(person)
        vehicle.on_board, vehicle.got_off = staying, len(leaving)
        for person in leaving:
            self._get_off(person, stop)
        if at_end:
            # Only a loop can have anyone left on board. They stay in their seats while the
            # driver has a break, and then carry on past the first stop.
            self._end_trip(vehicle)
            return
        # Drive straight past if nobody wants this stop, but never leave early.
        stopping = trip.line.vehicle.seconds_at_stop if leaving or self.queues.get(stop) else 0
        planned = vehicle.begins + trip.planned[vehicle.call]
        self._add(max(planned, self.clock + stopping), self._pull_away, vehicle)

    def _end_trip(self, vehicle: Vehicle) -> None:
        schedule = vehicle.plan.schedules[vehicle.line]
        if not vehicle.trip.going_back and schedule.back:
            departed = vehicle.begins - schedule.out.sets_off
            self._start_trip(vehicle, schedule.back, max(departed + schedule.back.sets_off, self.clock + SHORTEST_TURN))
            # Being late is measured from when it should have left.
            vehicle.begins = departed + schedule.back.sets_off
            return
        started = vehicle.begins - vehicle.trip.sets_off
        self._add(max(started + schedule.round_trip, self.clock + SHORTEST_TURN), self._ready, vehicle)

    def _ready(self, vehicle: Vehicle) -> None:
        """A vehicle is back at the start and has had its break."""
        self._pay_driver(vehicle)
        if not self._fits(vehicle):
            self._leave(vehicle)
        elif vehicle.line in self.overdue:
            self._start_round(vehicle)
        else:
            self._rest(vehicle)

    def _rest(self, vehicle: Vehicle) -> None:
        """Wait for a later departure, or go home if there are enough vehicles without this one."""
        schedule, resting = self.plan.schedules[vehicle.line], self.resting.setdefault(vehicle.line, [])
        upcoming = schedule.next_departure(self.clock)
        in_use = sum(1 for other in self.vehicles.values() if other.line == vehicle.line and self._could_serve(other))
        if upcoming is None or upcoming - self.clock > LONGEST_REST or in_use > schedule.vehicles_for_next(self.clock):
            self._leave(vehicle)
            return
        if resting:
            self._everyone_off(vehicle)         # another one leaves before this does
        resting.append(vehicle)
        for _ in resting[:-1]:                  # each one ahead of it takes an earlier departure
            upcoming = schedule.next_departure(upcoming) or upcoming
        self.film.rests.append((self.clock, vehicle.id, upcoming, len(vehicle.on_board)))

    def _everyone_off(self, vehicle: Vehicle) -> None:
        """People part way round a loop have to catch something else. They don't pay again."""
        people, vehicle.on_board = vehicle.on_board, []
        for person in people:
            self._decide_again(person, vehicle.trip.stops[-1])

    def _leave(self, vehicle: Vehicle) -> None:
        self._everyone_off(vehicle)
        del self.vehicles[vehicle.id]
        for resting in self.resting.values():
            if vehicle in resting:
                resting.remove(vehicle)
        self.film.gone.append((self.clock, vehicle.id))

    def _pay_driver(self, vehicle: Vehicle) -> None:
        self.today.cost += (self.clock - vehicle.paid_until) / HOUR * self.plan.rules.driver_cost
        vehicle.paid_until = self.clock

    def _is_under(self, trip: Trip, call: int) -> bool:
        """Whether most of the way to the next stop is in a tunnel."""
        if trip.line.mode.runs_on != "tracks":
            return False
        finder, pieces = trip.line.finder, [piece for path in trip.legs[call].paths for piece in path.pieces]
        return sum(finder.metres[piece.road] * (1 if finder.is_tunnel(piece) else -1) for piece in pieces) > 0

    def _shape_number(self, vehicle: Vehicle) -> int:
        """Give each different stretch of road a number, so the page only needs its shape once."""
        trip, call = vehicle.trip, vehicle.call
        if call not in trip.shapes:             # working out a shape is slow, so only do it once
            shape = tuple(leg_points(trip.legs[call], trip.line.finder))
            if shape not in self._numbers:
                self._numbers[shape] = len(self.shapes)
                self.shapes.append(shape)
            trip.shapes[call] = self._numbers[shape]
        return trip.shapes[call]

    # ------------------------------------------------ passengers

    def _people_set_off(self) -> None:
        """Choose who sets off in the next minute. Real arrivals are random, so these are too."""
        self._add(self.clock + MINUTE, self._people_set_off)
        if int(self.clock) % (10 * MINUTE) < MINUTE:
            self._lose_patience()
        self._people_set_off_for_events()
        crowd = self.plan.crowd(self.clock)
        if not crowd or crowd.per_hour <= 0:
            return
        vehicles = int(self.plan.rules.most_vehicles)
        for start, end, fare in crowd.pick(self.rng.poisson(crowd.per_hour / 60), self.rng):
            ready = self.clock + self.rng.random() * MINUTE
            arrives = crowd.time_to_leave(start, end, vehicles, ready, self.rng)
            if arrives is not None:
                self._add(arrives, self._reach_stop, Passenger(end, fare, vehicles, crowd), start)

    def _people_set_off_for_events(self) -> None:
        for day in (self.day - 1, self.day, self.day + 1):
            for event in self.plan.calendar.events_on(day):
                starts_at = (day - 1) * DAY + event.start * MINUTE
                ends_at = (day - 1) * DAY + event.end * MINUTE
                all_left_at = ends_at + event.leave_over * MINUTE
                if starts_at - (event.arrive_over + 120) * MINUTE <= self.clock < starts_at:
                    self._send(event, self._report_on(event, day, starts_at, ends_at, all_left_at), going_home=False)
                elif ends_at - MINUTE < self.clock < all_left_at:
                    self._send(event, self._report_on(event, day, starts_at, ends_at, all_left_at), going_home=True)
        for report in self.reports:
            if not report.is_over and self.clock > report.all_left_at + 20 * MINUTE and report.still_waiting <= 0:
                report.is_over = True
                if report.went_home or report.gave_up_home:
                    report.cleared_min = round((report.last_home_at - report.ends_at) / 60, 1)

    def _report_on(self, event, day: int, starts_at: float, ends_at: float, all_left_at: float) -> EventReport:
        report = next((r for r in self.reports if (r.id, r.day) == (event.id, day)), None)
        if not report:
            report = EventReport(event.id, event.name, day, starts_at, ends_at, all_left_at, round(event.people))
            self.reports = [*self.reports, report][-EVENTS_REMEMBERED:]
        # The event may have been edited since.
        report.name, report.starts_at, report.ends_at, report.all_left_at = event.name, starts_at, ends_at, all_left_at
        report.people = round(event.people)
        return report

    def _send(self, event, report: EventReport, going_home: bool) -> None:
        """People travelling to or from an event who set off in the next minute."""
        travel = self.plan.event_travel(event).setting_off(self.clock, report.starts_at, going_home)
        if travel is None:
            if going_home and report.came:      # nothing is running, so nobody can go back the way they came
                still_there = report.came - report.went_home - report.gave_up_home - report.stranded
                report.stranded += min(max(0, still_there), int(self.rng.poisson(report.came / event.leave_over)))
            return
        expected, first, last, walk, fare = travel
        crowd, vehicles = self.plan.crowd(self.clock), int(self.plan.rules.most_vehicles)
        names = self.plan.stop_ids
        for group in np.flatnonzero(counts := self.rng.poisson(expected)):
            for _ in range(counts[group]):
                person = Passenger(names[last[group]], fare, vehicles, crowd, event=report, going_home=going_home)
                report.still_waiting += going_home
                self._add(self.clock + self.rng.random() * MINUTE + walk[group], self._reach_stop, person, names[first[group]])

    def _give_up(self, person: Passenger) -> None:
        self.today.gave_up += 1
        if person.event:
            if person.going_home:
                person.event.gave_up_home += 1
            else:
                person.event.missed_it += 1
            self._no_longer_waiting(person)

    def _no_longer_waiting(self, person: Passenger) -> None:
        """Somebody leaving an event has got on something, or given up on it."""
        if person.going_home and not person.has_paid:
            person.event.still_waiting -= 1
            person.event.last_home_at = self.clock

    def _reach_stop(self, person: Passenger, stop: str) -> None:
        if person.crowd is None or person.crowd.plan is not self.plan:
            self._decide_again(person, stop)
            return
        person.suitable = person.crowd.suitable(stop, person.destination, person.vehicles_left)
        self._wait(person, stop)

    def _decide_again(self, person: Passenger, stop: str) -> None:
        """Find a way from here on the network as it is now."""
        # Late in an hour, the next bus may only be in the one after.
        crowd = self.plan.crowd(self.clock) or self.plan.crowd(self.clock + HOUR)
        if crowd and stop in self.plan.number and person.destination in self.plan.number:
            person.crowd, person.vehicles_left = crowd, int(self.plan.rules.most_vehicles)
            person.suitable = crowd.suitable(stop, person.destination, person.vehicles_left)
        else:
            person.suitable = {}
        self._wait(person, stop)

    def _wait(self, person: Passenger, stop: str) -> None:
        if not person.suitable:
            self._give_up(person)
            return
        person.waiting_since, person.wants = self.clock, person.crowd.wants(person.suitable)
        self.queues.setdefault(stop, []).append(person)
        wanted = self.wanted.setdefault(stop, Counter())
        wanted[person.wants] += 1
        self.film.queues.append((self.clock, stop, person.wants, wanted[person.wants]))
        if person.event and len(self.queues[stop]) > person.event.longest_queue:
            person.event.longest_queue, person.event.longest_queue_at = len(self.queues[stop]), stop

    def _set_queue(self, stop: str, people: list[Passenger]) -> None:
        """Replace a queue, and film whatever is different about it."""
        before, after = self.wanted.get(stop, Counter()), Counter(person.wants for person in people)
        self.queues[stop], self.wanted[stop] = people, after
        self.film.queues += [(self.clock, stop, wants, after[wants]) for wants in before if before[wants] != after[wants]]

    def _board(self, vehicle: Vehicle, stop: str) -> int:
        """Let on everybody who wants this vehicle, in the order they arrived, until it is full."""
        queue = self.queues.get(stop)
        if not queue:
            return 0
        trip, still_waiting, boarded, turned_away = vehicle.trip, [], 0, 0
        for person in queue:
            legs = self._legs_wanted(person, vehicle)
            if not legs:
                still_waiting.append(person)
            elif len(vehicle.on_board) < trip.line.vehicle.capacity:
                person.legs_left, person.turned_away = legs, 0
                vehicle.on_board.append(person)
                boarded += 1
                self.today.waited += self.clock - person.waiting_since
                if not person.has_paid:
                    if person.event:
                        self._no_longer_waiting(person)
                        if person.going_home:
                            person.event.went_home += 1
                        else:
                            person.event.came += 1
                    person.has_paid = True
                    self.today.journeys += 1
                    self.today.income += person.fare
            else:
                turned_away += 1
                person.turned_away += 1
                if person.event:
                    person.event.turned_away += 1
                    person.event.turned_away_at[stop] = person.event.turned_away_at.get(stop, 0) + 1
                if person.turned_away < self.plan.rules.full_limit:
                    still_waiting.append(person)
                else:
                    self._give_up(person)
        self.today.boardings += boarded
        self.today.by_route[vehicle.route] = self.today.by_route.get(vehicle.route, 0) + boarded
        if turned_away:
            self.today.turned_away += turned_away
            self.today.turned_away_at[stop] = self.today.turned_away_at.get(stop, 0) + turned_away
            self.film.turned_away.append((self.clock, stop, turned_away))
        if len(still_waiting) != len(queue):
            self._set_queue(stop, still_waiting)
        return boarded

    def _legs_wanted(self, person: Passenger, vehicle: Vehicle) -> int:
        """How many legs somebody would ride on this vehicle. 0 if it is no use to them."""
        trip, call = vehicle.trip, vehicle.call
        if vehicle.plan is person.crowd.plan:
            return person.suitable.get((*trip.key, call), 0)
        # The network has changed since it set off, so only use it if it goes all the way.
        onwards = trip.stops[call + 1:]
        return onwards.index(person.destination) + 1 if person.destination in onwards else 0

    def _get_off(self, person: Passenger, stop: str) -> None:
        if stop == person.destination:
            return
        if person.crowd.plan is not self.plan:
            self._decide_again(person, stop)
            return
        next_stop, walk = person.crowd.walks_to(stop, person.destination, person.vehicles_left)
        person.vehicles_left -= 1
        if next_stop == person.destination:
            return                                  # they walk the rest of the way
        if person.vehicles_left == 0:
            self._give_up(person)
        else:
            self._add(self.clock + walk, self._reach_stop, person, next_stop)

    def _lose_patience(self) -> None:
        patience = self.plan.rules.patience * MINUTE
        for stop, queue in list(self.queues.items()):
            staying = [person for person in queue if self.clock - person.waiting_since < patience]
            if len(staying) != len(queue):
                for person in queue:
                    if self.clock - person.waiting_since >= patience:
                        self._give_up(person)
                self._set_queue(stop, staying)
