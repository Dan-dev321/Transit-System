"""Turn a Demand into plain lists and dictionaries that can be sent to the page."""
from dataclasses import asdict

import numpy as np

from transit.assumptions import GROUP_LABELS, GROUP_SHARES
from transit.coming_and_going import MOST_PERCENT
from transit.demand import Demand

# How many of the busiest connections to send, so that the map stays readable.
MOST_INSIDE = 8
MOST_GATEWAYS = 6


def summarise(demand: Demand) -> dict:
    """Everything the page needs to draw the demand, for every hour of the day."""
    people = demand.people
    setting_off, arriving = demand.setting_off(), demand.arriving()
    return {
        "day": demand.day.label,
        "residents": round(people.residents),
        "groups": [{"label": GROUP_LABELS[group], "people": round(people.residents * share)}
                   for group, share in GROUP_SHARES.items()],
        # Everyone goes out and comes back, so each outing is two trips.
        "trips": round(2 * sum(trips.sum() for trips in demand.outings.values())),
        "trips_by_hour": _whole(setting_off.sum(axis=0)),
        "trips_by_purpose": [{"label": p.label, "trips": round(2 * demand.outings[p.id].sum())}
                             for p in demand.day.purposes],
        "coming_and_going": {
            name: {**asdict(getattr(demand.coming_and_going, name)), "most_percent": most}
            for name, most in MOST_PERCENT.items()
        },
        "warnings": demand.warnings,
        "neighbourhoods": [{"residents": round(residents), "zone": zone} for residents, zone in
                           zip(people.neighbourhood_residents, people.neighbourhood_zones)],
        "zones": [
            {"name": zone.name, "lat": zone.lat, "lon": zone.lon, "is_gateway": zone.is_gateway,
             "setting_off": _whole(setting_off[i]), "arriving": _whole(arriving[i])}
            for i, zone in enumerate(people.zones)
        ],
    }


def describe_zone(demand: Demand, number: int) -> dict:
    """Who lives in one zone, where they go, and who comes to it."""
    zone = demand.people.zones[number]
    everything = sum(demand.outings.values())
    outside = np.array([z.is_gateway for z in demand.people.zones])
    purposes = [(p.label, demand.outings[p.id]) for p in demand.day.purposes]
    return {
        "name": zone.name, "is_gateway": zone.is_gateway,
        "residents": round(zone.residents),
        "jobs": round(zone.capacity.get("work", 0)),
        "school_places": round(zone.capacity.get("study", 0)),
        "going": _connections(everything[number], outside, [(label, trips[number].sum()) for label, trips in purposes]),
        "coming": _connections(everything[:, number], outside, [(label, trips[:, number].sum()) for label, trips in purposes]),
    }


def _connections(people: np.ndarray, outside: np.ndarray, by_purpose: list) -> dict:
    order = [int(i) for i in np.argsort(-people) if people[i] >= 1]
    busiest = [i for i in order if not outside[i]][:MOST_INSIDE] + [i for i in order if outside[i]][:MOST_GATEWAYS]
    return {
        "people": round(people.sum()),
        "outside": round(people[outside].sum()),        # through the gateways
        "by_purpose": [{"label": label, "people": round(count)} for label, count in by_purpose if count >= 1],
        "zones": [{"zone": i, "people": round(people[i])} for i in busiest],
    }


def _whole(numbers: np.ndarray) -> list[int]:
    return [int(n) for n in np.rint(numbers)]
