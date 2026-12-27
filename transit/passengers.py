"""Work out who uses a network over one day, how it serves them, and who is left out."""
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from transit import assumptions as guess
from transit.calendar import DayKind
from transit.choices import share_using_transit
from transit.day_types import LEISURE_TRIPS, SHOPPING
from transit.demand import Demand
from transit.geometry import to_metres
from transit.journeys import DoorToDoor, Journeys, door_to_door, make_services, walk_to_stops
from transit.lines import Line
from transit.location import Location
from transit.network import Network
from transit.settings import make_rules


@dataclass
class LineUse:
    """How one route is used."""
    boardings: float = 0
    fullest: float = 0              # most people on one vehicle, on average
    fullest_hour: int | None = None
    fullness: list[float] = field(default_factory=lambda: [0.0] * 24)   # the same, for each hour
    costs: dict[str, float] = field(default_factory=dict)               # to run for one day
    income: float = 0               # fares, shared between routes by how many people each carries

    @property
    def cost(self) -> float:
        return sum(self.costs.values())


@dataclass
class Passengers:
    trips: float                                    # by any means
    could_switch: float                             # not counting people who drive through a gateway
    riders_by_hour: np.ndarray
    riders_by_purpose: dict[str, float]
    fixed_cost: float                               # to run for one day, on top of each route's own
    income: float                                   # from fares, in one day
    riders_from: np.ndarray                         # for each zone, whichever way they are going
    trips_from: np.ndarray
    average_walk_min: float
    average_wait_min: float
    average_ride_min: float
    vehicles_each: float                            # average boardings in one journey
    lines: list[LineUse]
    stop_boardings: np.ndarray
    leg_loads: list[tuple[list[float], list[float]]]    # for each line: people on each leg, out and back
    walk_from_homes: np.ndarray                     # minutes from each neighbourhood to its nearest stop
    warnings: list[str] = field(default_factory=list)

    @property
    def riders(self) -> float:
        return float(self.riders_by_hour.sum())


def departures_in_hour(line: Line, hour: int) -> int:
    """How many times a route sets off between, for example, 08:00 and 09:00."""
    # A departure at 24:30 is half past midnight, which counts as hour 0.
    return sum(1 for minute in line.timetable.times if minute // 60 % 24 == hour)


class Forecast:
    """Who would like to use a network, for any hour of the day.

    count_passengers adds up a whole day of this. The live world (world.py) uses it to decide
    how many people turn up at each stop.
    """

    def __init__(self, demand: Demand, network: Network, lines: list[Line], location: Location, rules=make_rules()):
        self.demand, self.lines, self.rules = demand, lines, rules
        zones, centre = demand.people.zones, (location.lat, location.lon)
        number = {stop.id: i for i, stop in enumerate(network.stops)}
        self.positions = np.array([to_metres(stop.point, centre) for stop in network.stops]).reshape(-1, 2)
        self.services = make_services(lines, number, rules)
        self.access = walk_to_stops(zones, self.positions, centre, rules)
        self.winnable, self.driving = _who_could_switch(zones, rules.can_drive / 100)
        # Fares can be different at busy times.
        self.fares = {is_peak: {purpose.id: _who_pays(purpose, rules, is_peak) for purpose in demand.day.purposes}
                      for is_peak in (False, True)}

    def choices(self, hour: int) -> "Choices | None":
        """How people would travel in this hour, or None if nothing sets off."""
        departures = [departures_in_hour(self.lines[service.line], hour) for service in self.services]
        if not any(departures):
            return None
        journeys = Journeys(self.services, departures, self.positions, self.rules)
        best = door_to_door(self.access, journeys.time, self.rules.walking_feels)
        # The share who travel depends on the fare, so work it out for each different one.
        share_at = {fare: share_using_transit(best.time, self.demand.people.distances, self.driving, fare, self.rules) * self.winnable
                    for fare in {fare for payers in self.fares[hour in guess.PEAK_HOURS].values() for fare in payers}}
        return Choices(departures, journeys, best, share_at)

    def travellers(self, hour: int, choices: "Choices", kind: DayKind | None = None, kept: float = 1):
        """Yield (purpose, fare, people), where people[i, j] travel from zone i to zone j.

        `kind` changes a typical weekday into another kind of day. `kept` is the share of
        shopping and leisure trips that still happen when an event draws people away.
        """
        for purpose in self.demand.day.purposes:
            leaving, returning = kind.hours(purpose) if kind else (purpose.leaving, purpose.returning)
            amount = kind.factors[purpose.id] / 100 if kind else 1
            if purpose.id in (SHOPPING, LEISURE_TRIPS):
                amount *= kept
            if not amount or not (leaving[hour] or returning[hour]):
                continue                        # nobody travels for this now
            trips = self.demand.outings[purpose.id]
            travelling = amount * (trips * leaving[hour] + trips.T * returning[hour])
            for fare, part in self.fares[hour in guess.PEAK_HOURS][purpose.id].items():
                yield purpose, fare, travelling * part * choices.share_at[fare]

    def between_stops(self, people: np.ndarray, choices: "Choices") -> np.ndarray:
        """Turn people travelling between zones into people travelling between stops."""
        stops = np.zeros((len(self.positions), len(self.positions)))
        np.add.at(stops, (choices.best.first_stop, choices.best.last_stop), people)
        return stops


@dataclass
class Choices:
    """How people would travel while each route runs a certain number of times an hour."""
    departures: list[int]                   # for each service
    journeys: Journeys
    best: DoorToDoor
    share_at: dict[float, np.ndarray]       # fare -> share of people who travel, for each pair of zones


def count_passengers(demand: Demand, network: Network, lines: list[Line], location: Location,
                     rules=make_rules()) -> Passengers:
    zones = demand.people.zones
    forecast = Forecast(demand, network, lines, location, rules)
    winnable, everything = forecast.winnable, sum(demand.outings.values())
    result = Passengers(
        trips=float(2 * everything.sum()), could_switch=float((everything * (winnable + winnable.T)).sum()),
        riders_by_hour=np.zeros(24), riders_by_purpose={purpose.id: 0.0 for purpose in demand.day.purposes}, income=0.0,
        fixed_cost=fixed_cost(network, rules),
        riders_from=np.zeros(len(zones)), trips_from=everything.sum(axis=1) + everything.sum(axis=0),
        average_walk_min=0, average_wait_min=0, average_ride_min=0, vehicles_each=0,
        lines=[LineUse(costs=running_costs(line, rules)) for line in lines],
        stop_boardings=np.zeros(len(network.stops)),
        leg_loads=[([0.0] * len(line.out), [0.0] * len(line.back)) for line in lines],
        walk_from_homes=_nearest_walk(location.neighbourhoods, forecast.positions, (location.lat, location.lon), rules),
    )

    walking = waiting = riding = 0.0
    # Many hours have the same timetable, so each different one is only worked out once.
    for hours in _hours_by_timetable(lines).values():
        choices = forecast.choices(hours[0])
        if not choices:
            continue
        for hour in hours:
            riders = np.zeros((len(zones), len(zones)))
            for purpose, fare, chosen in forecast.travellers(hour, choices):
                count = float(chosen.sum())
                result.riders_by_purpose[purpose.id] += count
                result.income += count * fare
                riders += chosen
            result.riders_by_hour[hour] = riders.sum()
            result.riders_from += (riders.sum(axis=1) + riders.sum(axis=0)) / 2
            walking += (riders * np.where(riders > 0, choices.best.walking_min, 0)).sum()

            loads = choices.journeys.load(forecast.between_stops(riders, choices), len(lines))
            waiting, riding = waiting + loads.waiting_min, riding + loads.riding_min
            result.stop_boardings += loads.boarding
            _record_loads(result, forecast.services, choices.departures, loads, hour)

    if result.riders > 0:
        result.average_walk_min = float(walking / result.riders)
        result.average_wait_min = float(waiting / result.riders)
        result.average_ride_min = float(riding / result.riders)
        result.vehicles_each = float(result.stop_boardings.sum() / result.riders)
        for use in result.lines:
            use.income = result.income * use.boardings / result.stop_boardings.sum()
    result.warnings = _find_problems(result, lines)
    return result


def fixed_cost(network: Network, rules) -> float:
    """What one day costs however many buses run."""
    return rules.overheads + rules.stop_cost * len(network.stops)


def running_costs(line: Line, rules=make_rules()) -> dict[str, float]:
    """What one day costs, in parts."""
    timetable, vehicle = line.timetable, line.vehicle
    hours = timetable.departures * timetable.round_trip_min / 60
    return {
        "drivers": hours * rules.driver_cost,
        "fuel": timetable.km_per_day * (vehicle.cost_per_km(rules) - vehicle.repairs_per_km),       # or electricity
        "repairs": timetable.km_per_day * vehicle.repairs_per_km,
        "vehicles": timetable.vehicles * vehicle.cost_per_day,
    }


def _who_pays(purpose, rules, is_peak: bool = False) -> dict[float, float]:
    """The different fares people pay when travelling for a purpose, and the share who pay each."""
    full = rules.fare * (rules.peak_fare / 100 if is_peak else 1)
    discounts = {guess.STUDENT: rules.student_fare, guess.RETIRED: rules.retired_fare}
    making = {group: guess.GROUP_SHARES[group] * rate for group, rate in purpose.outings.items()}
    if not making:
        return {full: 1.0}            # visitors from outside pay the full fare
    payers = defaultdict(float)
    for group, outings in making.items():
        payers[full * discounts.get(group, 100) / 100] += outings / sum(making.values())
    return dict(payers)


def _who_could_switch(zones: list, can_drive: float) -> tuple[np.ndarray, np.ndarray]:
    """For each pair of zones: could people use the network, and what share could drive?

    People who arrive by road are already in a car or coach, so they won't change to a
    bus. People who arrive at a station have no car with them.
    """
    by_road = np.array([zone.is_gateway and not zone.is_station for zone in zones], dtype=bool)
    by_train = np.array([zone.is_station for zone in zones], dtype=bool)
    winnable = ~(by_road[:, None] | by_road[None, :])
    driving = np.where(by_train[:, None] | by_train[None, :], 0.0, can_drive)
    return winnable.astype(float), driving


def _hours_by_timetable(lines: list[Line]) -> dict[tuple, list[int]]:
    hours = defaultdict(list)
    for hour in range(24):
        hours[(hour in guess.PEAK_HOURS, *(departures_in_hour(line, hour) for line in lines))].append(hour)
    return hours


def _record_loads(result: Passengers, services: list, departures: list, loads, hour: int) -> None:
    for i, boarded in enumerate(loads.boarding_line):
        result.lines[i].boardings += float(boarded)
    for service, runs, on_board in zip(services, departures, loads.on_board):
        legs = result.leg_loads[service.line][1 if service.going_back else 0]
        for leg in range(len(legs)):
            legs[leg] += float(on_board[leg])
        line = result.lines[service.line]
        if runs:
            line.fullness[hour] = max(line.fullness[hour], float(on_board.max() / runs))
        if line.fullness[hour] > line.fullest:
            line.fullest, line.fullest_hour = line.fullness[hour], hour


def _nearest_walk(places: list, stops: np.ndarray, centre, rules) -> np.ndarray:
    if not len(stops) or not places:
        return np.full(len(places), np.inf)
    return walk_to_stops(places, stops, centre, rules).minutes.min(axis=1)


def _find_problems(result: Passengers, lines: list[Line]) -> list[str]:
    return [
        f"Route {line.route.name} is too full around {use.fullest_hour:02}:00, with about {use.fullest:.0f} people for "
        f"each {line.vehicle.name} and room for {line.vehicle.capacity}. Run it more often, or use a larger vehicle."
        for line, use in zip(lines, result.lines) if use.fullest > line.vehicle.capacity
    ]
