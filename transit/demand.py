"""Work out where everyone wants to go on a given day, and when.

The result is the travel demand: every outing people would like to make, however they
travel. How many of them take a bus is a question for the simulation.
"""
from dataclasses import dataclass

import numpy as np

from transit import assumptions as guess
from transit.coming_and_going import ComingAndGoing, Settings, settle
from transit.day_types import (
    DAY_TYPES, LEISURE_TRIPS, SHOPPING, STUDY, VISITING, WORK, DayType,
)
from transit.location import Location
from transit.settings import make_rules
from transit.population import estimate_capacities, estimate_residents
from transit.zones import Zone, distances_between, make_zones

BALANCING_ROUNDS = 25


@dataclass
class People:
    """Who lives where and what is there. This part is slow, but never changes."""
    neighbourhood_residents: list[float]
    neighbourhood_zones: list[int]
    zones: list[Zone]
    distances: np.ndarray

    @property
    def residents(self) -> float:
        return sum(self.neighbourhood_residents)


@dataclass
class Demand:
    """`outings[purpose][i, j]` is how many people go from zone i to zone j and back."""
    people: People
    day: DayType
    outings: dict[str, np.ndarray]
    coming_and_going: ComingAndGoing
    warnings: list[str]

    def setting_off(self) -> np.ndarray:
        """Trips that begin in each zone (rows) in each hour (columns)."""
        return sum(
            np.outer(self.outings[p.id].sum(axis=1), p.leaving)         # going out, from home
            + np.outer(self.outings[p.id].sum(axis=0), p.returning)     # coming back
            for p in self.day.purposes
        )

    def arriving(self) -> np.ndarray:
        """Trips that end in each zone (rows) in each hour (columns)."""
        return sum(
            np.outer(self.outings[p.id].sum(axis=0), p.leaving)
            + np.outer(self.outings[p.id].sum(axis=1), p.returning)
            for p in self.day.purposes
        )


def count_people(location: Location, known_population: float | None = None,
                 people_per_home: float = guess.PEOPLE_PER_HOME, homes_occupied: float = guess.HOMES_OCCUPIED) -> People:
    residents = estimate_residents(location.neighbourhoods, known_population, people_per_home, homes_occupied)
    zones, home_zones = make_zones(location, residents, estimate_capacities(location.places))
    return People(residents, home_zones, zones, distances_between(zones, (location.lat, location.lon)))


def work_out_demand(people: People, settings: Settings, day: DayType = DAY_TYPES["weekday"], rules=make_rules()) -> Demand:
    zones = people.zones
    residents = np.array([zone.residents for zone in zones])
    gateways = np.array([zone.gateway_weight for zone in zones])
    gateway_shares = gateways / gateways.sum() if gateways.any() else gateways

    # ---- how many outings residents make, and what there is to go to
    leaving_home, attraction = {}, {}
    for purpose in day.purposes:
        per_person = sum(guess.GROUP_SHARES[group] * rate for group, rate in purpose.outings.items())
        leaving_home[purpose.id] = residents * per_person
        attraction[purpose.id] = np.array([zone.capacity.get(purpose.id, 0) for zone in zones])
    attraction[VISITING] = attraction.get(SHOPPING, 0) + attraction.get(LEISURE_TRIPS, 0)

    flows = settle(settings, people.residents, {p: float(v.sum()) for p, v in leaving_home.items()},
                   {p: float(v.sum()) for p, v in attraction.items()}, bool(gateways.any()))
    coming_in = {
        WORK: flows.work_in.people * (1 - flows.study_share_in),
        STUDY: flows.work_in.people * flows.study_share_in,
        VISITING: flows.visitors.people,
    }
    going_out = _split_leaving(flows, leaving_home)

    # ---- turn those totals into trips between zones
    outings = {}
    for purpose in day.purposes:
        from_home, places = leaving_home[purpose.id], attraction[purpose.id]
        total = from_home.sum()
        share_leaving = going_out.get(purpose.id, 0) / total if total > 0 else 0
        if not places.any():
            share_leaving = 1.0 if gateways.any() else 0    # there is nowhere to go inside the circle

        trips = gravity(from_home * (1 - share_leaving), places, people.distances,
                        purpose.usual_distance_m, fill_evenly=purpose.id in (WORK, STUDY))
        trips += np.outer(from_home * share_leaving, gateway_shares)
        # People from outside have already come a long way, so distance inside the
        # circle doesn't put them off: they simply go where the most is.
        if places.any():
            trips += np.outer(gateway_shares * coming_in.get(purpose.id, 0), places / places.sum())
        outings[purpose.id] = trips * rules.travel / 100 * getattr(rules, f"travel_{purpose.id}") / 100

    demand = Demand(people, day, outings, flows, [])
    demand.warnings = _find_problems(demand, attraction)
    return demand


def gravity(leaving: np.ndarray, attraction: np.ndarray, distances: np.ndarray,
            usual_distance_m: float, fill_evenly: bool = False) -> np.ndarray:
    """Share out the people leaving each zone among the places they could go.

    Like gravity, the pull of a place grows with its size and fades with distance:

        pull of j on i = attraction[j] * exp(-distance[i, j] / usual_distance)

    With fill_evenly, zones also receive people in proportion to their size. That suits
    work and school, where a place can only take so many however close it is. Adjusting
    rows and columns in turn until both are right is called iterative proportional fitting.
    """
    if leaving.sum() <= 0 or attraction.sum() <= 0:
        return np.zeros((len(leaving), len(attraction)))
    pull = attraction * np.exp(-distances / usual_distance_m)
    rows = np.divide(leaving, pull.sum(axis=1), out=np.zeros(len(leaving)), where=leaving > 0)
    trips = pull * rows[:, None]
    if fill_evenly:
        wanted = attraction * leaving.sum() / attraction.sum()
        for _ in range(BALANCING_ROUNDS):
            trips *= _ratio(wanted, trips.sum(axis=0))
            trips *= _ratio(leaving, trips.sum(axis=1))[:, None]
    return trips


def _ratio(wanted: np.ndarray, actual: np.ndarray) -> np.ndarray:
    return np.divide(wanted, actual, out=np.zeros(len(wanted)), where=actual > 0)


def _split_leaving(flows: ComingAndGoing, leaving_home: dict) -> dict[str, float]:
    """Divide the residents who leave into workers and students."""
    workers, students = (leaving_home[p].sum() if p in leaving_home else 0 for p in (WORK, STUDY))
    students_out = min(flows.leaving.people * flows.study_share_leaving, students)
    workers_out = min(flows.leaving.people - students_out, workers)
    # If there weren't enough workers to make up the number, take more students.
    return {WORK: workers_out, STUDY: min(flows.leaving.people - workers_out, students)}


def _find_problems(demand: Demand, attraction: dict) -> list[str]:
    """Point out numbers that don't fit together, without refusing them."""
    warnings = []
    if demand.people.residents <= 0:
        warnings.append("No homes were found here, so there are no residents to make trips.")

    inside = np.array([not zone.is_gateway for zone in demand.people.zones], dtype=bool)

    def times_over(purposes: list[str], capacity: float) -> float:
        people = sum(demand.outings[p][:, inside].sum() for p in purposes if p in demand.outings)
        return people / capacity if capacity > 0 else 0

    visits = attraction[VISITING].sum() if VISITING in attraction else 0
    crowding = times_over([SHOPPING, LEISURE_TRIPS, VISITING], visits)
    if crowding > 2 and demand.coming_and_going.visitors.people > 0:
        warnings.append(f"That is about {crowding:.0f} times the visitors the shops and leisure places here would "
                        "normally take. Lower the number of visitors unless this is a very busy place.")
    jobs = sum(attraction[p].sum() for p in (WORK, STUDY) if p in attraction)
    if times_over([WORK, STUDY], jobs) > 1.2:
        warnings.append("More people are working and studying here than there seem to be jobs and school places for.")
    return warnings
