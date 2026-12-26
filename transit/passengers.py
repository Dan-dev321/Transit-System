"""Work out who uses a network over one day, how it serves them, and who is left out."""
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from transit import assumptions as guess
from transit.choices import share_using_transit
from transit.demand import Demand
from transit.geometry import to_metres
from transit.journeys import Journeys, door_to_door, make_services, walk_to_stops
from transit.lines import Line, make_timetable
from transit.location import Location
from transit.network import Network
from transit.settings import make_rules


@dataclass
class LineUse:
    """How one route is used."""
    boardings: float = 0
    fullest: float = 0              # most people on one vehicle, on average
    fullest_hour: int | None = None
    cost: float = 0                 # to run for one day
    income: float = 0               # fares, shared between routes by how many people each carries


@dataclass
class Passengers:
    trips: float                                    # by any means
    could_switch: float                             # not counting people who drive through a gateway
    riders_by_hour: np.ndarray
    riders_by_purpose: dict[str, float]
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
    route = line.route
    times = range(route.first, route.last + 1, route.every)
    # A departure at 24:30 is half past midnight, which counts as hour 0.
    return sum(1 for minute in times if minute // 60 % 24 == hour)


def count_passengers(demand: Demand, network: Network, lines: list[Line], location: Location,
                     rules=make_rules()) -> Passengers:
    people = demand.people
    zones, centre = people.zones, (location.lat, location.lon)
    number = {stop.id: i for i, stop in enumerate(network.stops)}
    positions = np.array([to_metres(stop.point, centre) for stop in network.stops]).reshape(-1, 2)
    services = make_services(lines, number)
    access = walk_to_stops(zones, positions, centre, rules.longest_walk)
    winnable, driving = _who_could_switch(zones, rules.can_drive / 100)

    everything = sum(demand.outings.values())
    result = Passengers(
        trips=float(2 * everything.sum()), could_switch=float((everything * (winnable + winnable.T)).sum()),
        riders_by_hour=np.zeros(24), riders_by_purpose={purpose.id: 0.0 for purpose in demand.day.purposes}, income=0.0,
        riders_from=np.zeros(len(zones)), trips_from=everything.sum(axis=1) + everything.sum(axis=0),
        average_walk_min=0, average_wait_min=0, average_ride_min=0, vehicles_each=0,
        lines=[LineUse(cost=running_cost(line, rules)) for line in lines],
        stop_boardings=np.zeros(len(network.stops)),
        leg_loads=[([0.0] * len(line.out), [0.0] * len(line.back)) for line in lines],
        walk_from_homes=_nearest_walk(location.neighbourhoods, positions, centre),
    )
    if not services:
        return result

    walking = waiting = riding = 0.0
    fares = {purpose.id: _who_pays(purpose, rules) for purpose in demand.day.purposes}
    # Many hours have the same timetable, so each different one is only worked out once.
    for departures, hours in _hours_by_timetable(lines).items():
        if not any(departures):
            continue
        per_service = [departures[service.line] for service in services]
        journeys = Journeys(services, per_service, positions, rules)
        best = door_to_door(access, journeys.time, rules.walking_feels)
        # The share who travel depends on the fare, so work it out for each different one.
        share_at = {fare: share_using_transit(best.time, people.distances, driving, fare, rules) * winnable
                    for fare in {fare for payers in fares.values() for fare in payers}}

        for hour in hours:
            riders = np.zeros_like(best.time)
            for purpose in demand.day.purposes:
                trips = demand.outings[purpose.id]
                travelling = trips * purpose.leaving[hour] + trips.T * purpose.returning[hour]
                for fare, part in fares[purpose.id].items():
                    chosen = travelling * part * share_at[fare]
                    count = float(chosen.sum())
                    result.riders_by_purpose[purpose.id] += count
                    result.income += count * fare
                    riders += chosen
            result.riders_by_hour[hour] = riders.sum()
            result.riders_from += (riders.sum(axis=1) + riders.sum(axis=0)) / 2
            walking += (riders * np.where(riders > 0, best.walking_min, 0)).sum()

            between_stops = np.zeros((len(positions), len(positions)))
            np.add.at(between_stops, (best.first_stop, best.last_stop), riders)
            loads = journeys.load(between_stops, len(lines))
            waiting, riding = waiting + loads.waiting_min, riding + loads.riding_min
            result.stop_boardings += loads.boarding
            _record_loads(result, services, per_service, loads, hour)

    if result.riders > 0:
        result.average_walk_min = float(walking / result.riders)
        result.average_wait_min = float(waiting / result.riders)
        result.average_ride_min = float(riding / result.riders)
        result.vehicles_each = float(result.stop_boardings.sum() / result.riders)
        for use in result.lines:
            use.income = result.income * use.boardings / result.stop_boardings.sum()
    result.warnings = _find_problems(result, lines)
    return result


def running_cost(line: Line, rules=make_rules()) -> float:
    """What one day costs: drivers, distance, and having the vehicles at all."""
    timetable, vehicle = make_timetable(line, rules), line.vehicle
    hours = timetable.departures * timetable.round_trip_min / 60
    per_km = vehicle.litres_per_100km / 100 * rules.fuel_price + vehicle.repairs_per_km
    return hours * rules.driver_cost + timetable.km_per_day * per_km + timetable.vehicles * vehicle.cost_per_day


def _who_pays(purpose, rules) -> dict[float, float]:
    """The different fares people pay when travelling for a purpose, and the share who pay each."""
    discounts = {guess.STUDENT: rules.student_fare, guess.RETIRED: rules.retired_fare}
    making = {group: guess.GROUP_SHARES[group] * rate for group, rate in purpose.outings.items()}
    if not making:
        return {rules.fare: 1.0}            # visitors from outside pay the full fare
    payers = defaultdict(float)
    for group, outings in making.items():
        payers[rules.fare * discounts.get(group, 100) / 100] += outings / sum(making.values())
    return dict(payers)


def _who_could_switch(zones: list, can_drive: float) -> tuple[np.ndarray, np.ndarray]:
    """For each pair of zones: could people use the network, and what share could drive?

    People who arrive by road are already in a car or coach, so they won't change to a
    bus. People who arrive at a station have no car with them.
    """
    by_road = np.array([zone.is_gateway and not zone.is_station for zone in zones])
    by_train = np.array([zone.is_station for zone in zones])
    winnable = ~(by_road[:, None] | by_road[None, :])
    driving = np.where(by_train[:, None] | by_train[None, :], 0.0, can_drive)
    return winnable.astype(float), driving


def _hours_by_timetable(lines: list[Line]) -> dict[tuple, list[int]]:
    hours = defaultdict(list)
    for hour in range(24):
        hours[tuple(departures_in_hour(line, hour) for line in lines)].append(hour)
    return hours


def _record_loads(result: Passengers, services: list, departures: list, loads, hour: int) -> None:
    for i, boarded in enumerate(loads.boarding_line):
        result.lines[i].boardings += float(boarded)
    for service, runs, on_board in zip(services, departures, loads.on_board):
        legs = result.leg_loads[service.line][1 if service.going_back else 0]
        for leg in range(len(legs)):
            legs[leg] += float(on_board[leg])
        line = result.lines[service.line]
        if runs and on_board.max() / runs > line.fullest:
            line.fullest, line.fullest_hour = float(on_board.max() / runs), hour


def _nearest_walk(places: list, stops: np.ndarray, centre) -> np.ndarray:
    if not len(stops) or not places:
        return np.full(len(places), np.inf)
    return walk_to_stops(places, stops, centre).minutes.min(axis=1)


def _find_problems(result: Passengers, lines: list[Line]) -> list[str]:
    return [
        f"Route {line.route.name} is too full around {use.fullest_hour:02}:00, with about {use.fullest:.0f} people for "
        f"each {line.mode.vehicle} and room for {line.vehicle.capacity}. Run it more often, or use a larger vehicle."
        for line, use in zip(lines, result.lines) if use.fullest > line.vehicle.capacity
    ]
