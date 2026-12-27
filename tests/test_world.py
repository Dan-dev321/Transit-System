"""Tests for the live world."""
import copy
import random
from dataclasses import replace

import pytest

from tests.test_demand import homes, make_town, place
from tests.test_network import COLORS, grid, network_of, route, stop
from tests.test_passengers import town_with_buses
from transit import storage
from transit.coming_and_going import Settings
from transit.demand import count_people, work_out_demand
from transit.lines import Pathfinders, trace_network
from transit.live_plan import DAY, LivePlan
from transit.location import Road
from transit.network import LOOP, Network, NetworkStop, Route, Shift, tidy
from transit.network_report import leg_points
from transit.passengers import count_passengers
from transit.settings import make_rules
from transit.world import HOUR, MINUTE, Film, World
from transit.world_report import describe_film, describe_stop, describe_vehicle, describe_world
from web.server import create_app


def plan_for(town, network, **changes):
    rules, finders = make_rules(changes), Pathfinders(town)
    lines = trace_network(network, finders, rules)
    return LivePlan(network, lines, work_out_demand(count_people(town), Settings(visitors=0)), finders, rules)


def world_for(town, network, seed=1, **changes):
    return World(plan_for(town, network, **changes), seed=seed)


def days_of(world, days):
    world.advance(days * DAY + 1)
    return world.days


# ---------------------------------------------------------------- does it agree with the forecast?

def test_the_days_average_out_to_the_forecast():
    town, network = town_with_buses(every=10)
    plan = plan_for(town, network)
    expected = count_passengers(plan.forecast.demand, network, plan.forecast.lines, town, plan.rules)
    days = [day for day in days_of(World(plan, seed=1), 20)[1:] if day.kind == "Weekday"]

    def average(name):
        return sum(getattr(day, name) for day in days) / len(days)
    assert average("journeys") == pytest.approx(expected.riders, rel=0.06)
    assert average("boardings") == pytest.approx(expected.stop_boardings.sum(), rel=0.06)
    assert average("income") == pytest.approx(expected.income, rel=0.08)
    assert average("cost") == pytest.approx(sum(use.cost for use in expected.lines), rel=0.01)
    assert average("waited") / average("boardings") / 60 == pytest.approx(expected.average_wait_min, rel=0.15)


def test_no_two_days_are_the_same_but_a_seed_repeats_them():
    first, again = (days_of(world_for(*town_with_buses(), seed=5), 2) for _ in range(2))
    assert first == again and first[0].journeys != first[1].journeys


# ---------------------------------------------------------------- the clock and the timetable

def test_buses_leave_on_time_and_never_early():
    town, network = town_with_buses(every=15)
    world = world_for(town, network)
    world.film = Film()
    world.advance(12 * HOUR)
    assert all(hop["late"] < 1 for hop in world.film.hops)
    schedule = world.plan.schedules["1:large"]
    first_leg = world.shapes.index(tuple(leg_points(schedule.line.out[0], world.plan.pathfinders["roads"])))
    leaves = [hop["leaves"] for hop in world.film.hops if hop["shape"] == first_leg]
    on_time = [7.25 * HOUR + 15 * MINUTE * i for i in range(20)]
    assert len(leaves) == 20 and all(0 <= real - planned < MINUTE for real, planned in zip(leaves, on_time))
    assert len(world.vehicles) == schedule.line.timetable.vehicles


def test_buses_after_midnight_belong_to_the_day_before():
    town, network = town_with_buses(first=20 * 60, last=25 * 60, every=60)
    schedule = plan_for(town, network).schedules["1:large"]
    assert schedule.next_departure(1 * HOUR) == 20 * HOUR
    assert schedule.next_departure(23.5 * HOUR) == 24 * HOUR
    assert schedule.next_departure(24 * HOUR) == 25 * HOUR
    assert schedule.next_departure(25 * HOUR) == 44 * HOUR


def test_service_stops_for_the_night():
    world = world_for(*town_with_buses())
    world.advance(DAY + 3 * HOUR)
    assert world.day == 2 and not world.vehicles and not any(world.queues.values())
    world.advance(DAY + 8 * HOUR)
    assert world.vehicles


def test_it_doesnt_matter_how_often_the_page_asks():
    slow, quick = (world_for(*town_with_buses(), seed=3) for _ in range(2))
    slow.advance(20 * HOUR)
    while quick.clock < 20 * HOUR:
        quick.advance(quick.clock + 7)
    assert slow.today == quick.today


# ---------------------------------------------------------------- full buses

def busy(town):
    town.neighbourhoods[0].homes = 20_000
    town.places = [place("office", "building=office", 52.640, size=600)]


def test_people_are_left_behind_when_buses_are_full():
    town, network = town_with_buses(every=60)
    busy(town)
    network.garage[0].seats, network.garage[0].standing = 5, 5
    world = world_for(town, network)
    world.film = Film()
    world.advance(10 * HOUR)
    assert max(hop["on_board"] for hop in world.film.hops) == 10
    assert world.today.turned_away > 100 and world.today.gave_up > 50 and world.film.turned_away
    assert sum(world.today.turned_away_at.values()) == world.today.turned_away


def test_big_crowds_make_buses_late():
    town, network = town_with_buses(every=30)
    busy(town)
    network.garage[0].seats = 500
    world = world_for(town, network)
    world.film = Film()
    world.advance(10 * HOUR)
    assert max(hop["late"] for hop in world.film.hops) > MINUTE


# ---------------------------------------------------------------- at the end of the line

def test_spare_buses_go_home_when_there_is_less_to_do():
    town, network = town_with_buses(every=5)
    world = world_for(town, network)
    before = len(world.vehicles)
    fewer = copy.deepcopy(network)
    fewer.routes[0].shifts[0].every = 30
    world.change_plan(plan_for(town, fewer))
    world.advance(world.clock + 2 * HOUR)
    assert len(world.vehicles) <= world.plan.schedules["1:large"].line.timetable.vehicles < before


def test_everyone_gets_off_at_the_end_of_the_line():
    town, network = town_with_buses(every=40)
    busy(town)
    world = world_for(town, network)
    world.film, seen = Film(), 0
    while world.clock < 12 * HOUR:
        world.advance(world.clock + 5 * MINUTE)
        for resting in world.resting.values():
            seen += len(resting)
            assert all(not vehicle.on_board for vehicle in resting)
    assert seen and world.film.rests
    # What the page shows after the last stop has to be empty too.
    ends = world.plan.schedules["1:large"].out.stops[-1]
    assert all(hop["staying_on"] == 0 for hop in world.film.hops if hop["to"] == ends)
    assert any(hop["on_board"] for hop in world.film.hops)


def loop_of_four(every=20):
    """Homes by the last stop and shops by the second, so people ride past the first stop."""
    corners = [(52.640, -7.250), (52.640, -7.235), (52.650, -7.235), (52.650, -7.250)]
    town = make_town(
        neighbourhoods=[replace(homes("Homes", 52.650, 1500), lon=-7.250)],
        places=[place("shop", "shop=mall", *corners[1], size=150)],
        roads=[Road(i, (i + 1) % 4, [corners[i], corners[(i + 1) % 4]], 1000, "secondary", 50, True, f"Side {i}") for i in range(4)])
    stops = [NetworkStop(name, name, *corner) for name, corner in zip("abcd", corners)]
    return town, network_of(*stops, routes=[route("1", list("abcd"), shape=LOOP, every=every)])


def test_people_stay_on_a_loop_past_its_first_stop():
    town, network = loop_of_four()
    world = world_for(town, network)
    world.film = Film()
    world.advance(20 * HOUR)
    through = [hop for hop in world.film.hops if hop["to"] == "a" and hop["staying_on"]]
    assert len(through) > 10
    # They are the same people when it sets off again, not a new crowd from the stop.
    after = {hop["leaves"]: hop for hop in world.film.hops if hop["vehicle"] == through[0]["vehicle"]}
    following = after[min(time for time in after if time > through[0]["leaves"])]
    assert following["to"] == "b" and following["on_board"] >= through[0]["staying_on"]
    assert world.today.boardings < world.today.journeys * 1.05


def test_nobody_is_trapped_on_a_loop():
    town, network = loop_of_four()
    world = world_for(town, network)
    world.advance(12 * HOUR)
    changed = copy.deepcopy(network)
    changed.routes[0].stops = ["a", "c", "d"]
    world.change_plan(plan_for(town, tidy(changed)))
    world.advance(17 * HOUR)
    world.change_plan(plan_for(town, network))
    world.advance(29.5 * HOUR)                  # half past five the next morning, when nothing runs
    assert not world.vehicles


def test_the_forecast_counts_the_break_on_a_loop():
    town, network = loop_of_four()
    waits = []
    for shortest in (0, 25):
        waits.append(plan_for(town, network, shortest_break=shortest, break_share=0).choices(12).journeys.time[3, 1])
    assert waits[1] > waits[0]


def test_people_going_round_a_loop_only_pay_once():
    town, network = town_with_buses(every=10, shape=LOOP)
    days = days_of(world_for(town, network), 2)
    assert days[1].boardings >= days[1].journeys and days[1].income <= days[1].journeys * 1.5
    assert days[1].gave_up < days[1].journeys * 0.02


def test_the_number_of_buses_follows_the_timetable():
    town, network = town_with_buses(shifts=[Shift("large", 360, 600, count=3), Shift("large", 600, 960, count=1), Shift("large", 960, 1320, count=4)])
    world = world_for(town, network)
    counts = []
    for hour in (9, 13, 19, 23.5):
        world.advance(hour * HOUR)
        counts.append(len(world.vehicles))
    assert counts == [3, 1, 4, 0]


# ---------------------------------------------------------------- who is waiting for what

def test_people_only_board_buses_that_go_their_way():
    """Two routes share the first stop and then part."""
    town, network = town_with_buses(every=15)
    town.places.append(place("shop", "shop=mall", 52.650, size=100))        # near the middle stop
    a, b, c = network.stops
    network.routes = [route("south", [a.id, b.id, c.id], every=15), route("short", [a.id, b.id], every=15)]
    world = world_for(town, network)
    wanted, boarded = set(), 0
    for _ in range(200):
        world.advance(world.clock + MINUTE)
        for vehicle in world.vehicles.values():
            for person in vehicle.on_board:
                boarded += 1
                onwards = vehicle.trip.stops[vehicle.call:]
                assert person.destination in onwards or person.vehicles_left > 1      # or they will change
        for stop_id, queue in world.queues.items():
            assert sum(world.wanted[stop_id].values()) == len(queue)
            wanted |= {(person.destination, person.wants) for person in queue if stop_id == a.id}
    assert boarded
    assert (c.id, "south") in wanted                    # only one route goes all the way
    assert (b.id, "short,south") in wanted              # either will do


def test_looking_closer_at_a_stop_and_a_bus():
    town, network = town_with_buses(every=10)
    busy(town)
    world = world_for(town, network)
    world.advance(8.6 * HOUR)
    stop_id = max(world.queues, key=lambda s: len(world.queues[s]))
    seen = describe_stop(world, stop_id)
    assert seen["waiting"] == len(world.queues[stop_id]) == sum(row["people"] for row in seen["going_to"])
    assert seen["departures"] and all(world.clock <= d["time"] < world.clock + HOUR for d in seen["departures"][:2])
    vehicle = max(world.vehicles.values(), key=lambda v: len(v.on_board))
    assert sum(row["people"] for row in describe_vehicle(world, vehicle.id)["getting_off"]) == len(vehicle.on_board)
    assert describe_vehicle(world, 999) == {"getting_off": []}


# ---------------------------------------------------------------- changing the network while it runs

def test_buses_already_out_finish_before_the_change():
    town, network = town_with_buses(every=15)
    world = world_for(town, network)
    old = set(world.vehicles)
    changed = copy.deepcopy(network)
    changed.routes[0].shifts[0].vehicle = "small"
    world.change_plan(plan_for(town, changed))
    assert set(world.vehicles) >= {v.id for v in world.vehicles.values() if v.id in old}
    world.advance(world.clock + 16 * MINUTE)
    kinds = {v.trip.line.vehicle.id for v in world.vehicles.values()}
    assert "small" in kinds
    world.advance(world.clock + HOUR)
    assert {v.trip.line.vehicle.id for v in world.vehicles.values()} == {"small"}


def test_a_deleted_route_empties_and_nobody_waits_for_it():
    town, network = town_with_buses()
    world = world_for(town, network)
    world.change_plan(plan_for(town, Network("Empty")))
    assert not any(world.queues.values())
    world.advance(world.clock + 2 * HOUR)
    assert not world.vehicles and world.day == 1
    world.change_plan(plan_for(town, network))          # and it can come back
    world.advance(world.clock + HOUR)
    assert world.vehicles


def test_random_changes_never_break_it():
    rng = random.Random(4)
    town = grid()
    town.neighbourhoods, town.places = town_with_buses()[0].neighbourhoods, town_with_buses()[0].places
    stops = [stop(f"s{i}", 200 * (i % 3), 200 * (i // 3)) for i in range(9)]
    network = network_of(*stops, routes=[route("r1", ["s0", "s2", "s8"], every=6)])
    world = world_for(town, tidy(network))
    for i in range(60):
        world.advance(world.clock + rng.uniform(30, 2 * HOUR))
        network = copy.deepcopy(network)
        if rng.random() < 0.4 or not network.routes:
            network.routes.append(Route(f"n{i}", "n", COLORS[0], stops=rng.sample([s.id for s in stops], 4), shape=rng.choice([LOOP, "there_and_back"]),
                                        shifts=[Shift(rng.choice(["small", "large"]), 360, rng.randint(400, 1500), every=rng.randint(2, 40))
                                                for _ in range(rng.randint(1, 3))]))
        elif rng.random() < 0.5:
            network.routes.remove(rng.choice(network.routes))
        else:
            rng.choice(rng.choice(network.routes).shifts).every = rng.randint(1, 60)
        world.change_plan(plan_for(town, tidy(network)))
        for vehicle in world.vehicles.values():
            assert len(vehicle.on_board) <= vehicle.trip.line.vehicle.capacity
        assert all(stop_id in world.plan.number for stop_id, queue in world.queues.items() if queue)
        assert describe_film(world, 0)["clock"] == world.clock
    assert world.day > 1


# ---------------------------------------------------------------- saving, and the server

def test_a_saved_world_carries_on():
    town, network = town_with_buses()
    world = world_for(town, network)
    world.advance(2 * DAY + 9 * HOUR)
    again = World(plan_for(town, network), saved=world.to_save())
    assert (again.clock, again.today, again.days) == (world.clock, world.today, world.days) and again.vehicles


def test_the_world_on_the_page(tmp_path):
    town, network = town_with_buses()
    storage.save_location(town, tmp_path)
    storage.add_network("test", network, tmp_path)
    page = create_app(tmp_path).test_client()
    address = "/api/locations/test/networks/test/world"
    start = page.get(address).json
    assert start["today"]["day"] == 1 and start["hops"] and start["first_shape"] == 0
    known = len(start["shapes"])
    film = page.post(f"{address}/advance", json={"seconds": 600, "shapes_known": known}).json
    assert film["clock"] == start["clock"] + 600 and film["first_shape"] == known and film["hops"]
    assert page.get(f"{address}/look?stop=a").json["departures"]
    assert "getting_off" in page.get(f"{address}/look?vehicle=1").json
    # An edit is noticed without being told about it.
    network.routes = []
    storage.save_network("test", "test", network, tmp_path)
    page.post(f"{address}/advance", json={"seconds": 7200, "skip": True})
    assert page.get(address).json["hops"] == []
    # It is still there after the app is closed, and can be started again.
    clock = create_app(tmp_path).test_client().get(address).json["clock"]
    assert clock == start["clock"] + 7800
    assert page.delete(address).json["clock"] == start["clock"]
    for seconds in (0, -5, 10**9, "soon", None):
        assert page.post(f"{address}/advance", json={"seconds": seconds}).status_code == 400
    page.delete("/api/locations/test/networks/test")
    assert not list((tmp_path / "worlds" / "test").glob("*")) and page.get(address).status_code == 404
    assert describe_world(world_for(town, network))["hops"] == []


# ---------------------------------------------------------------- several types of bus on one route

def test_two_types_of_bus_share_a_route():
    shifts = [Shift("large", 360, 1380, count=2), Shift("small", 420, 570, count=2)]
    town, network = town_with_buses(shifts=shifts)
    busy(town)
    world = world_for(town, network)
    world.film = Film()
    world.advance(8.5 * HOUR)
    assert {v.trip.line.vehicle.id for v in world.vehicles.values()} == {"large", "small"}
    assert {hop["route"] for hop in world.film.hops} == {"1"}           # the page only sees one route
    assert all(hop["on_board"] <= hop["capacity"] for hop in world.film.hops)
    assert {hop["kind"] for hop in world.film.hops if hop["on_board"]} == {"55-seat bus", "20-seat bus"}
    assert all(wants == "1" for wanted in world.wanted.values() for wants in wanted)
    world.advance(12 * HOUR)
    assert {v.trip.line.vehicle.id for v in world.vehicles.values()} == {"large"}      # the shuttles have gone home


def test_extra_buses_agree_with_the_forecast():
    town, network = town_with_buses(shifts=[Shift("large", 360, 1380, every=20), Shift("small", 420, 1200, every=20)])
    plan = plan_for(town, network)
    expected = count_passengers(plan.forecast.demand, network, plan.forecast.lines, town, plan.rules)
    days = [day for day in days_of(World(plan, seed=2), 13)[1:] if day.kind == "Weekday"]
    assert sum(day.journeys for day in days) / len(days) == pytest.approx(expected.riders, rel=0.06)
    assert sum(day.cost for day in days) / len(days) == pytest.approx(sum(use.cost for use in expected.lines), rel=0.02)
