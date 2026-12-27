"""Turn what has happened in the live world into plain lists that can be sent to the page."""
from collections import Counter
from dataclasses import asdict

from transit.calendar import DAY_NAMES
from transit.world import Totals, World

DAYS_TO_SHOW = 7
MOST_ROWS = 8                   # destinations and departures to list for one stop


def describe_world(world: World) -> dict:
    """Everything as it is now, for a page that has just opened."""
    return {
        **_describe(world, shapes_known=0),
        "hops": [vehicle.hop for vehicle in world.vehicles.values() if vehicle.hop],
        "queues": [(world.clock, stop, wants, people) for stop, wanted in world.wanted.items() for wants, people in wanted.items()],
        "rests": [], "gone": [], "turned_away": [],
    }


def describe_film(world: World, shapes_known: int) -> dict:
    """What has happened since last time. The page already has the first `shapes_known` shapes."""
    film = world.film
    return {
        **_describe(world, shapes_known),
        "hops": film.hops, "queues": film.queues, "rests": film.rests, "gone": film.gone, "turned_away": film.turned_away,
    }


def _describe(world: World, shapes_known: int) -> dict:
    return {
        "clock": world.clock,
        "first_shape": shapes_known, "shapes": world.shapes[shapes_known:],
        "today": _describe_day(world.today),
        "days": [_describe_day(totals) for totals in world.days[-DAYS_TO_SHOW:]],
        "reports": [asdict(report) for report in world.reports],
        "week": _describe_week(world),
    }


def _describe_week(world: World) -> list[dict]:
    """Today and the six days after it: what kind of day each is, and what is on."""
    calendar = world.plan.calendar
    return [{
        "day": day, "weekday": DAY_NAMES[(day - 1) % 7], "kind": calendar.kind_of(day).name,
        "events": [{"id": event.id, "name": event.name, "start": event.start, "end": event.end} for event in calendar.events_on(day)],
    } for day in range(world.day, world.day + 7)]


def _describe_day(totals: Totals) -> dict:
    return {**asdict(totals), "income": round(totals.income), "cost": round(totals.cost),
            "wait_min": round(totals.waited / 60 / totals.boardings, 1) if totals.boardings else None}


def describe_stop(world: World, stop: str) -> dict:
    """Who is waiting at a stop, where they are going, and what leaves next."""
    going_to = Counter((person.destination, person.wants) for person in world.queues.get(stop, []))
    departures = []
    for schedule in world.plan.schedules.values():
        for trip in (schedule.out, schedule.back):
            for call, called in enumerate(trip.stops[:-1] if trip else []):
                time = schedule.next_call(trip, call, world.clock) if called == stop else None
                if time is not None:
                    departures.append({"route": schedule.line.route.id, "towards": trip.stops[-1], "time": time})
    return {
        "waiting": sum(going_to.values()),
        "going_to": [{"stop": to, "routes": wants.split(","), "people": people}
                     for (to, wants), people in going_to.most_common(MOST_ROWS)],
        "departures": sorted(departures, key=lambda departure: departure["time"])[:MOST_ROWS],
    }


def describe_vehicle(world: World, number: int) -> dict:
    """Where the people on a vehicle are getting off, in the order it gets there."""
    vehicle = world.vehicles.get(number)
    if not vehicle:
        return {"getting_off": []}
    legs = Counter(person.legs_left for person in vehicle.on_board)
    stops = vehicle.trip.stops
    round_trip = len(stops) - 1         # legs until a loop is back at its first stop
    return {"getting_off": [{"stop": stops[(vehicle.call + left) % round_trip or round_trip], "people": legs[left]}
                            for left in sorted(legs)[:MOST_ROWS]]}
