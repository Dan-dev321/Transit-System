"""Tests for the settings, ticket prices and the garage."""
import json

import numpy as np
import pytest

from tests.test_network import URL, grid, network_of, page, route, stop      # noqa: F401 (page is a fixture)
from tests.test_passengers import town_with_buses
from transit import assumptions as guess
from transit import settings, storage
from transit.coming_and_going import Settings
from transit.day_types import WEEKDAY
from transit.demand import count_people, work_out_demand
from transit.lines import Pathfinders, trace, trace_network
from transit.network import Shift
from transit.passengers import _who_pays, count_passengers
from transit.settings import make_rules
from transit.vehicles import usual_garage


def result_with(town=None, network=None, **changes):
    if not town:
        town, network = town_with_buses()
    rules = make_rules(changes)
    lines = trace_network(network, Pathfinders(town), rules)
    demand = work_out_demand(count_people(town, people_per_home=rules.people_per_home, homes_occupied=rules.homes_occupied),
                             Settings(visitors=0), rules=rules)
    return count_passengers(demand, network, lines, town, rules)


# ---------------------------------------------------------------- the list of settings

def test_every_setting_makes_sense():
    ids = [setting.id for setting in settings.SETTINGS]
    assert len(set(ids)) == len(ids)
    for setting in settings.SETTINGS:
        assert setting.belongs_to in (settings.PLAN, settings.PLACE)
        assert setting.least <= setting.default <= setting.most
        if setting.choices:
            assert setting.default in [value for value, _ in setting.choices]
            assert all(setting.least <= value <= setting.most for value, _ in setting.choices)


def test_a_plan_and_its_place_are_combined():
    rules = make_rules({"traffic": 0.75}, {"fare": 3})
    assert (rules.traffic, rules.fare, rules.can_drive) == (0.75, 3, guess.CAN_DRIVE)
    assert settings.without_defaults({"fare": guess.FARE, "driver_cost": 50}) == {"driver_cost": 50}


@pytest.mark.parametrize("values", [{"fare": -1}, {"fare": "free"}, {"fare": True}, {"fare": float("nan")}, {"traffic": 1}, {"magic": 1}])
def test_impossible_values_are_noticed(values):
    assert settings.find_mistake(values, settings.PLAN)


# ---------------------------------------------------------------- what the settings do

def test_higher_fares_put_people_off():
    free, usual, dear = (result_with(fare=fare) for fare in (0, 1.5, 6))
    assert free.riders > usual.riders > dear.riders and free.income == 0
    assert usual.income == pytest.approx(sum(use.income for use in usual.lines))
    assert usual.income < usual.riders * 1.5        # because some people pay less


def test_who_pays_what():
    purposes = {purpose.id: _who_pays(purpose, make_rules({"fare": 2})) for purpose in WEEKDAY.purposes}
    assert purposes["work"] == {2: 1} and purposes["study"] == {1: 1} and purposes["visiting"] == {2: 1}
    assert set(purposes["shopping"]) == {0, 1, 2} and sum(purposes["shopping"].values()) == pytest.approx(1)


def test_expensive_fuel_moves_drivers_onto_buses():
    usual, dear = result_with(), result_with(fuel_price=5)
    assert dear.riders > usual.riders and dear.lines[0].cost > usual.lines[0].cost


def test_traffic_slows_buses_down():
    town, network = town_with_buses()
    minutes = [trace(network.routes[0], network, Pathfinders(town), make_rules({"traffic": traffic}))[0].timetable.minutes_out
               for traffic in (1, 0.5)]
    at_stops = 2 * 30 / 60
    assert minutes[1] - at_stops == pytest.approx(2 * (minutes[0] - at_stops))


def test_the_other_settings_push_the_right_way():
    usual = result_with().riders
    for more in ({"fuss": 5}, {"no_car": 40}, {"parking": 30}, {"can_drive": 30}, {"car_kph": 10}, {"people_per_home": 4}, {"value_of_time": 40}):
        assert result_with(**more).riders > usual, more
    for fewer in ({"waiting_feels": 4}, {"boarding_feels": 20}, {"longest_walk": 0.05}, {"sensitivity": 0.12}):
        assert result_with(**fewer).riders < usual, fewer


def test_rush_hour_prices_only_apply_in_the_rush():
    usual, dear = result_with(), result_with(peak_fare=300)
    assert dear.riders_by_hour[8] < usual.riders_by_hour[8] and dear.riders_by_hour[12] == pytest.approx(usual.riders_by_hour[12])


def test_stops_and_offices_add_to_the_cost():
    town, network = town_with_buses()
    assert result_with(town, network, stop_cost=10, overheads=500).fixed_cost == 530


def test_people_going_out_more_means_more_of_every_trip():
    people = count_people(town_with_buses()[0])
    usual, more = (work_out_demand(people, Settings(), rules=make_rules({"travel": travel})) for travel in (100, 150))
    assert sum(more.outings.values()).sum() == pytest.approx(1.5 * sum(usual.outings.values()).sum())


def test_people_who_wont_change_only_take_one_bus():
    town, network = town_with_buses()
    assert result_with(town, network, most_vehicles=1).vehicles_each == pytest.approx(1)


def test_no_sensitivity_means_choosing_at_random():
    town, network = town_with_buses()
    result = result_with(town, network, sensitivity=0)
    # Three options, so a third of everyone who has a bus to catch.
    assert 0.15 < result.riders / result.could_switch < 1 / 3 and np.isfinite(result.income)


# ---------------------------------------------------------------- vehicles

def test_a_small_bus_costs_less_but_fills_up():
    town, network = town_with_buses(every=60)
    town.neighbourhoods[0].homes = 4000
    network.routes[0].shifts[0].vehicle = "large"
    large = result_with(town, network)
    network.routes[0].shifts[0].vehicle = "small"
    small = result_with(town, network)
    assert small.lines[0].cost < large.lines[0].cost and small.riders == pytest.approx(large.riders)
    assert not large.warnings and "larger vehicle" in small.warnings[0]


def test_older_files_still_open(tmp_path):
    storage.save_location(grid(), tmp_path)
    storage.add_network("test", network_of(stop("a", 0, 0), stop("b", 200, 0), routes=[route("1", ["a", "b"])]), tmp_path)
    path = tmp_path / "networks" / "test" / "test.json"
    data = json.loads(path.read_text())
    del data["garage"], data["settings"], data["routes"][0]["shifts"]
    data["routes"][0] |= {"mode": "bus", "first": 400, "last": 900, "every": 12}
    path.write_text(json.dumps(data))
    network = storage.load_network("test", "test", tmp_path)
    assert network.routes[0].shifts == [Shift("large", 400, 900, every=12)] and network.settings == {}

    # The version after that could divide the day into periods.
    data["routes"][0] |= {"vehicle": "small", "periods": [{"start": 360, "end": 600, "buses": 3, "every": None}, {"start": 600, "end": 900, "buses": None, "every": 20}]}
    path.write_text(json.dumps(data))
    assert storage.load_network("test", "test", tmp_path).routes[0].shifts == [Shift("small", 360, 600, count=3), Shift("small", 600, 900, every=20)]

    (tmp_path / "settings").mkdir()
    (tmp_path / "settings" / "test.json").write_text('{"work_in": null, "visitors": 80, "leaving": null, "can_drive": 40}')
    assert storage.load_settings("test", tmp_path) == Settings(visitors=80, changed={"can_drive": 40})


# ---------------------------------------------------------------- the server

BODY = {"name": "Plan", "stops": [], "routes": []}


def test_changing_settings_on_the_page(page):       # noqa: F811
    page.post(URL, json={"name": "Plan"})
    saved = page.put(f"{URL}/plan", json={**BODY, "settings": {"fare": 2, "driver_cost": guess.DRIVER_COST}}).json
    assert saved["network"]["settings"] == {"fare": 2}
    assert page.put("/api/locations/test/settings", json={"changed": {"traffic": 0.75}}).json["changed"] == {"traffic": 0.75}
    assert page.put("/api/locations/test/settings", json={"visitors": 10}).json["changed"] == {"traffic": 0.75}
    assert page.get("/api/locations/nowhere/settings").status_code == 404
    listed = page.get("/api/settings").json["adjustable"]
    assert {setting["id"] for setting in listed} == set(settings.BY_ID)
    # A plan's settings can't be saved for a place, or the other way round.
    assert page.put("/api/locations/test/settings", json={"changed": {"fare": 2}}).status_code == 400
    assert page.put(f"{URL}/plan", json={**BODY, "settings": {"traffic": 1}}).status_code == 400


@pytest.mark.parametrize("change", [{"seats": 0}, {"seats": "many"}, {"name": " "}, {"mode": "rocket"}, {"wings": 2}, {"top_speed_kph": 0}, None])
def test_impossible_vehicles_are_refused(page, change):     # noqa: F811
    page.post(URL, json={"name": "Plan"})
    good = vars(usual_garage()[0])
    assert page.put(f"{URL}/plan", json={**BODY, "garage": [good]}).status_code == 200
    garage = [] if change is None else [{**good, **change}]
    assert page.put(f"{URL}/plan", json={**BODY, "garage": garage}).status_code == 400


@pytest.mark.parametrize("fewer", [{"travel_work": 10}, {"homes_occupied": 40}, {"walking_kph": 2}])
def test_the_less_common_settings_do_something(fewer):
    assert result_with(**fewer).riders < result_with().riders


def test_longer_breaks_need_more_buses():
    usual, long = result_with(), result_with(break_share=50, shortest_break=30)
    assert long.lines[0].costs["drivers"] > usual.lines[0].costs["drivers"]
    assert long.lines[0].costs["fuel"] == usual.lines[0].costs["fuel"]


def test_each_page_has_fewer_settings_than_the_next():
    counts = [sum(setting.page == page for setting in settings.SETTINGS) for page in settings.PAGES]
    assert 0 < counts[0] < counts[1] < counts[2] and sum(counts) == len(settings.SETTINGS)
