"""Tests for days of the week, special days and events."""
import copy

import numpy as np
import pytest

from tests.test_demand import place
from tests.test_network import at
from tests.test_passengers import town_with_buses
from transit import calendar as diary
from transit import storage
from transit.calendar import Calendar, DayKind, Event, Place, SpecialDay, When, find_mistake, percentages, read_calendar, usual_days
from transit.coming_and_going import Settings
from transit.day_types import WEEKDAY, WEEKEND_HOURS
from transit.demand import count_people, work_out_demand
from transit.event_travel import EventTravel, _spread
from transit.lines import Pathfinders, trace
from transit.live_plan import DAY, LivePlan
from transit.location import Stop
from transit.settings import make_rules
from transit.world import HOUR, MINUTE, World
from web.server import create_app

SOUTH = Place("Stadium", *at(0, -1100))         # next to the last stop


def event(**changes):
    values = dict(id="e1", name="Match", place=SOUTH, when=When(day=2), start=15 * 60, end=17 * 60, outside=0, locals=400)
    return Event(**{**values, **changes})


def plan_with(calendar, every=10, town=None, network=None, **changes):
    usual_town, usual_network = town_with_buses(every=every)
    town, network = town or usual_town, network or usual_network
    town.places.append(place("shop", "shop=mall", 52.6405, size=60))
    rules, finders = make_rules(changes), Pathfinders(town)
    lines = [trace(r, network, finders, rules) for r in network.routes]
    return LivePlan(network, lines, work_out_demand(count_people(town), Settings(visitors=0)), finders, rules, calendar)


def world_with(calendar, **options):
    return World(plan_with(calendar, **options), seed=1)


# ---------------------------------------------------------------- the calendar

def test_the_week_starts_on_a_monday():
    calendar = Calendar()
    assert [calendar.kind_of(day).name for day in range(1, 9)] == ["Weekday"] * 5 + ["Saturday", "Sunday", "Weekday"]


def test_when_things_happen():
    assert [day for day in range(1, 12) if When(day=3, lasts=2).includes(day)] == [3, 4]
    assert [day for day in range(1, 16) if When(weekdays=[0, 6]).includes(day)] == [1, 7, 8, 14, 15]
    assert not When(weekdays=[6]).includes(0)


def test_a_later_special_day_wins():
    first, second = (SpecialDay(name, DayKind(name, percentages(1, 1, 1, 1, 1, 1)), When(day=2)) for name in ("a", "b"))
    calendar = Calendar(special=[first, second])
    assert calendar.kind_of(2).name == "b" and calendar.kind_of(3).name == "Weekday"


def test_the_weekend_hours_add_up():
    for leaving, returning in WEEKEND_HOURS.values():
        assert sum(leaving) == pytest.approx(1) and sum(returning) == pytest.approx(1)
    assert set(WEEKEND_HOURS) < {purpose.id for purpose in WEEKDAY.purposes}


def test_the_examples_can_be_used():
    for kind in diary.SPECIAL_EXAMPLES:
        assert find_mistake(Calendar(special=[SpecialDay("d1", kind, When(day=1))])) is None
    for example in diary.EVENT_EXAMPLES:
        values = {name: value for name, value in example.items() if name not in ("suits", "weekday")}
        assert find_mistake(Calendar(events=[Event(id="e1", place=SOUTH, when=When(weekdays=[example["weekday"]]), **values)])) is None


# ---------------------------------------------------------------- whole days

def test_quiet_days_are_quieter():
    nothing = SpecialDay("d1", DayKind("Shut", percentages(0, 0, 0, 0, 0, 0)), When(day=2))
    double = SpecialDay("d2", DayKind("Double", percentages(*[200] * 6)), When(day=3))
    world = world_with(Calendar(special=[nothing, double]))
    world.advance(7 * DAY + 1)
    journeys = {day.day: day.journeys for day in world.days}
    kinds = [day.kind for day in world.days]
    assert kinds == ["Weekday", "Shut", "Double", "Weekday", "Weekday", "Saturday", "Sunday"]
    assert journeys[2] == 0 and journeys[3] > 1.6 * journeys[4] and journeys[7] < journeys[4]


# ---------------------------------------------------------------- getting to an event

def test_everyone_arrives_and_leaves_once():
    minutes = np.arange(0, 7200, 60)
    assert _spread(minutes, 1800, 3600, 0.65).sum() == pytest.approx(1)
    assert _spread(minutes, 1800, 3600, 0.65).argmax() == pytest.approx((1800 + 0.65 * 3600) / 60, abs=2)


def total(travel, going_home):
    starts_at = DAY + 15 * HOUR
    times = np.arange(DAY + 10 * HOUR, DAY + 20 * HOUR, 60)
    sent = [travel.setting_off(t, starts_at, going_home) for t in times if (t >= starts_at) == going_home]
    return sum(part[0].sum() for part in sent if part)


def test_people_from_outside_only_use_buses_if_they_need_to():
    town, network = town_with_buses(stations=[Stop(*at(50, 1550), "train", "North")])

    def riders(**mix):
        return total(EventTravel(event(locals=0, outside=1000, **mix), plan_with(Calendar(), town=copy.deepcopy(town), network=network)), False)
    assert riders(by_train=0, by_park_and_ride=0) == 0
    assert riders(by_train=100, by_park_and_ride=0) > 100
    assert riders(by_train=0, by_park_and_ride=100) > riders(by_train=100, by_park_and_ride=0)


def test_park_and_ride_is_by_the_furthest_stop_unless_chosen():
    plan = plan_with(Calendar())
    mix = dict(locals=0, outside=100, by_train=0, by_park_and_ride=100)
    assert EventTravel(event(**mix), plan).distances[0] == pytest.approx(2650, abs=20)
    chosen = Place("Field", *at(0, 0))
    assert EventTravel(event(**mix, park_and_ride=chosen), plan).distances[0] == pytest.approx(1100, abs=20)


def test_harder_parking_means_more_people_on_buses():
    plan = plan_with(Calendar())
    easy, hard = (total(EventTravel(event(parking=parking), plan), False) for parking in (0, 60))
    assert hard > easy > 0
    # About as many want to go home by bus as came.
    assert total(EventTravel(event(parking=0), plan), True) == pytest.approx(easy, rel=0.1)


# ---------------------------------------------------------------- the whole event

def test_an_event_fills_the_buses_and_is_reported():
    calendar = Calendar(events=[event(locals=3000, parking=60)])
    world = world_with(calendar)
    world.advance(3 * DAY)
    report, = world.reports
    assert (report.day, report.people, report.is_over) == (2, 3000, True)
    assert report.came > 100 and report.went_home > 100 and report.still_waiting == 0
    assert report.turned_away == sum(report.turned_away_at.values()) > 0
    assert report.longest_queue > 50 and report.cleared_min > 10
    assert world.days[1].journeys > world.days[0].journeys


def test_more_buses_cope_better():
    calendar = Calendar(events=[event(locals=3000, parking=60)])
    few, many = (world_with(calendar, every=every) for every in (20, 3))
    for world in (few, many):
        world.advance(3 * DAY)
    assert many.reports[0].went_home > few.reports[0].went_home
    assert many.reports[0].cleared_min < few.reports[0].cleared_min


def test_people_are_stranded_when_the_last_bus_has_gone():
    calendar = Calendar(events=[event(start=21 * 60, end=25 * 60, locals=2000, parking=60)])
    world = world_with(calendar)            # the last bus is at 23:00
    world.advance(3 * DAY)
    report, = world.reports
    assert report.came > 50 and 0 < report.stranded <= report.came and report.went_home == 0


def test_diverted_people_skip_their_usual_trip():
    def kept(diverted, locals_=100):
        plan = plan_with(Calendar(events=[event(diverted=diverted, locals=locals_)]))
        return plan._share_kept(2, 15), plan._share_kept(2, 8), plan._share_kept(3, 15)
    assert kept(0) == (1, 1, 1)
    during, before, next_day = kept(100)
    assert during < 1 and before == next_day == 1
    assert kept(100, 100_000)[0] == 0           # never less than nothing


def test_an_event_can_be_added_and_removed_while_the_world_runs():
    world = world_with(Calendar())
    world.advance(DAY + 14 * HOUR)
    world.change_plan(plan_with(Calendar(events=[event(locals=3000, parking=60)])))
    world.advance(DAY + 15 * HOUR + 10 * MINUTE)
    assert world.reports[0].came > 0 and not world.reports[0].is_over
    world.change_plan(plan_with(Calendar()))
    world.advance(4 * DAY)
    assert world.reports[0].went_home == 0


def test_reports_survive_closing_the_app():
    calendar = Calendar(events=[event(locals=1000)])
    world = world_with(calendar)
    world.advance(3 * DAY + 9 * HOUR)
    again = World(plan_with(calendar), saved=world.to_save())
    assert again.reports == world.reports and again.days == world.days


# ---------------------------------------------------------------- the server

def test_saving_a_calendar(tmp_path):
    town, network = town_with_buses()
    storage.save_location(town, tmp_path)
    storage.add_network("test", network, tmp_path)
    page = create_app(tmp_path).test_client()
    address = "/api/locations/test/calendar"
    empty = page.get(address).json
    assert read_calendar(empty) == Calendar()
    body = {**empty, "events": [{"id": "e1", "name": "Match", "place": vars(SOUTH), "when": {"day": 1}, "start": 600, "end": 700, "outside": 5, "locals": 50}]}
    assert page.put(address, json=body).json["events"][0]["parking"] == 15
    world = page.get("/api/locations/test/networks/test/world").json
    assert world["week"][0]["events"][0]["name"] == "Match" and world["week"][5]["kind"] == "Saturday"
    assert len(page.get("/api/settings").json["purposes"]) == 6
    assert page.get("/api/locations/nowhere/calendar").status_code == 404
    page.delete("/api/locations/test")
    assert not list((tmp_path / "calendars").glob("*"))


@pytest.mark.parametrize("change", [
    {"name": " "}, {"start": 1500}, {"end": 100}, {"outside": -1}, {"locals": "lots"}, {"by_train": 60, "by_park_and_ride": 60},
    {"when": {"day": 0}}, {"when": {}}, {"when": {"weekdays": [9]}}, {"place": None}, {"arrive_over": 0}, {"wings": 1},
    {"place": {"name": "Moon", "lat": 999, "lon": 0}},
])
def test_impossible_events_are_refused(tmp_path, change):
    storage.save_location(town_with_buses()[0], tmp_path)
    page = create_app(tmp_path).test_client()
    good = {"id": "e1", "name": "Match", "place": vars(SOUTH), "when": {"day": 1}, "start": 600, "end": 700, "outside": 5, "locals": 50}
    body = page.get("/api/locations/test/calendar").json
    assert page.put("/api/locations/test/calendar", json={**body, "events": [good]}).status_code == 200
    assert page.put("/api/locations/test/calendar", json={**body, "events": [{**good, **change}]}).status_code == 400


def test_impossible_days_are_refused():
    for factors in ({"work": 50}, {**percentages(1, 1, 1, 1, 1, 1), "work": -5}, percentages("x", 1, 1, 1, 1, 1)):
        assert find_mistake(Calendar(special=[SpecialDay("d1", DayKind("Odd", factors), When(day=1))]))
    assert find_mistake(Calendar(usual={"weekday": usual_days()["weekday"]}))
