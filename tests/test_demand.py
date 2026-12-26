"""Tests for the travel demand model."""
import numpy as np
import pytest

from transit import assumptions as guess
from transit import storage
from transit.coming_and_going import Settings
from transit.day_types import DAY_TYPES, WEEKDAY, DayType
from transit.demand import count_people, gravity, work_out_demand
from transit.demand_report import describe_zone, summarise
from transit.location import FORMAT, Location, Neighbourhood, Place, Road, Stop
from transit.population import estimate_capacities, estimate_residents
from transit.zones import find_gateways
from web.server import create_app


def square(lat, lon, metres):
    """A square outline with its corner at this point."""
    up, right = metres / 111_195, metres / 67_460
    return [(lat, lon), (lat, lon + right), (lat + up, lon + right), (lat + up, lon), (lat, lon)]


def homes(name, lat, count):
    return Neighbourhood(name, lat, -7.25, count, 0, [])


def place(category, tag, lat=52.65, lon=-7.25, size=0, name="", building=True):
    outline = square(lat, lon, size) if size else None
    middle = (lat + size / 2 / 111_195, lon + size / 2 / 67_460)
    return Place(*middle, category, tag, building, name, area_m2=size * size or None, outline=outline)


def make_town(**changes):
    """Two neighbourhoods, a school, shops, offices, and a main road out of town."""
    parts = dict(
        name="Test", lat=52.65, lon=-7.25, radius_m=2000, source="", saved_on="", format=FORMAT,
        neighbourhoods=[homes("North Road", 52.660, 400), homes("South Road", 52.640, 200)],
        places=[place("education", "building=school", 52.655, size=60), place("shop", "shop=supermarket", 52.65, size=50),
                place("office", "building=office", 52.645, size=60), place("leisure", "amenity=pub", 52.651, size=20)],
        roads=[Road(1, -1, [(52.65, -7.25), (52.668, -7.25)], 2000, "primary", 60, False, "Dublin Road")],
    )
    return Location(**{**parts, **changes})


# ---------------------------------------------------------------- people and buildings

def test_the_assumptions_fit_together():
    assert sum(guess.GROUP_SHARES.values()) == pytest.approx(1)
    for day in DAY_TYPES.values():
        for purpose in day.purposes:
            assert len(purpose.leaving) == len(purpose.returning) == 24
            assert sum(purpose.leaving) == pytest.approx(1) and sum(purpose.returning) == pytest.approx(1)
            assert set(purpose.outings) <= set(guess.GROUP_SHARES)


def test_residents_come_from_homes():
    residents, = estimate_residents([homes("Street", 52.65, 100)])
    assert residents == pytest.approx(100 * 0.92 * 2.74)


def test_a_block_of_flats_counts_as_several_homes():
    flats = Neighbourhood("Flats", 52.65, -7.25, 1, 0, [], home_outlines=[square(52.65, -7.25, 30)])
    residents, = estimate_residents([flats])
    assert residents == pytest.approx(900 * 2 / 110 * 0.92 * 2.74, rel=0.01)


def test_a_known_population_replaces_the_estimate():
    residents = estimate_residents([homes("A", 52.65, 300), homes("B", 52.65, 100)], known_population=2000)
    assert residents == pytest.approx([1500, 500])


def test_a_school_mapped_three_ways_is_counted_once():
    grounds = place("education", "amenity=school", size=200, name="St Test's", building=False)
    building = place("education", "building=school", size=60)
    dot = Place(52.6502, -7.2497, "education", "amenity=school", False, "St Test's")
    pupils = sum(c.amounts.get("study", 0) for c in estimate_capacities([grounds, building, dot]))
    assert pupils == pytest.approx(3600 / guess.FLOOR_PER_STUDENT_M2)


def test_a_small_business_does_not_fill_a_huge_building():
    factory = place("industry", "building=industrial", size=100)
    gym = Place(52.6504, -7.2495, "leisure", "leisure=fitness_centre", False, "Gym")
    visits = sum(c.amounts.get("leisure", 0) for c in estimate_capacities([factory, gym]))
    assert visits == pytest.approx(150 * guess.MOST_TIMES_USUAL * guess.VISITS_PER_M2["leisure"])


# ---------------------------------------------------------------- gateways

def test_gateways_are_main_roads_at_the_edge_and_stations():
    crossing = Road(1, -1, [(52.65, -7.25), (52.668, -7.25)], 2000, "primary", 60, False, "Dublin Road")
    other_side = Road(-2, 2, [(52.668, -7.2501), (52.65, -7.2501)], 2000, "primary", 60, True, "Dublin Road")
    side_street = Road(3, -3, [(52.65, -7.25), (52.632, -7.25)], 2000, "residential", 30, False, "Lane")
    town_road = Road(4, 5, [(52.65, -7.25), (52.65, -7.24)], 700, "primary", 60, False, "Main Street")
    gateways = find_gateways(make_town(roads=[crossing, other_side, side_street, town_road],
                                       stops=[Stop(52.651, -7.244, "train", "Central"), Stop(52.65, -7.25, "bus", "High Street")]))
    assert [gateway.name for gateway in gateways] == ["Dublin Road (north)", "Central station"]


# ---------------------------------------------------------------- the gravity model

def test_gravity_prefers_near_and_large():
    leaving, distances = np.array([100.0, 0, 0]), np.array([[100, 1000, 2000]] * 3)
    trips = gravity(leaving, np.array([0.0, 50, 50]), distances, usual_distance_m=1000)[0]
    assert trips.sum() == pytest.approx(100)
    assert trips[1] / trips[2] == pytest.approx(np.e)       # 1 km closer, with a usual distance of 1 km
    larger = gravity(leaving, np.array([0.0, 50, 500]), distances, usual_distance_m=1000)[0]
    assert larger[2] > larger[1]


def test_filling_evenly_gets_rows_and_columns_right():
    leaving, places = np.array([300.0, 100, 0]), np.array([10.0, 20, 70])
    distances = np.array([[100, 900, 2000], [900, 100, 1200], [2000, 1200, 100]])
    trips = gravity(leaving, places, distances, 1000, fill_evenly=True)
    assert trips.sum(axis=1) == pytest.approx(leaving)
    assert trips.sum(axis=0) == pytest.approx([40, 80, 280], rel=0.001)


# ---------------------------------------------------------------- the whole day

def test_everyone_who_sets_off_arrives_and_comes_back():
    demand = work_out_demand(count_people(make_town()), Settings())
    setting_off, arriving = demand.setting_off(), demand.arriving()
    assert setting_off.sum(axis=0) == pytest.approx(arriving.sum(axis=0))       # in every hour
    assert setting_off.sum(axis=1) == pytest.approx(arriving.sum(axis=1))       # in every zone
    assert setting_off.sum() == pytest.approx(2 * sum(trips.sum() for trips in demand.outings.values()))


def test_residents_make_the_expected_number_of_outings():
    people = count_people(make_town())
    demand = work_out_demand(people, Settings(work_in=0, visitors=0))
    expected = sum(guess.GROUP_SHARES[g] * rate for p in WEEKDAY.purposes for g, rate in p.outings.items())
    assert sum(t.sum() for t in demand.outings.values()) == pytest.approx(people.residents * expected)


def test_percentages_are_of_residents():
    people = count_people(make_town())
    demand = work_out_demand(people, Settings(work_in=25, visitors=300, leaving=10))
    gateway = [zone.is_gateway for zone in people.zones].index(True)
    everything = sum(demand.outings.values())
    assert demand.outings["visiting"].sum() == pytest.approx(3 * people.residents)
    assert everything[gateway].sum() == pytest.approx(3.25 * people.residents)
    # Nowhere in this town offers health care, so those outings leave too.
    leaving = demand.outings["work"][:, gateway].sum() + demand.outings["study"][:, gateway].sum()
    assert leaving == pytest.approx(0.10 * people.residents)


def test_nobody_leaves_who_does_not_work_or_study():
    demand = work_out_demand(count_people(make_town()), Settings(leaving=100))
    assert demand.coming_and_going.leaving.people == pytest.approx(
        demand.outings["work"].sum() + demand.outings["study"].sum() - demand.coming_and_going.work_in.people)


def test_estimates_follow_the_balance_of_homes_and_jobs():
    commuter_town = work_out_demand(count_people(make_town(places=[place("office", "building=office", size=10)])), Settings())
    business_park = work_out_demand(count_people(make_town(places=[place("office", "building=office", size=300)])), Settings())
    assert commuter_town.coming_and_going.leaving.percent > 40 > commuter_town.coming_and_going.work_in.percent
    assert business_park.coming_and_going.work_in.percent > commuter_town.coming_and_going.work_in.percent


def test_without_gateways_nobody_comes_or_goes():
    demand = work_out_demand(count_people(make_town(roads=[])), Settings(visitors=300))
    assert demand.coming_and_going.visitors.people == 0 and demand.outings["visiting"].sum() == 0


def test_an_empty_place_does_not_break():
    demand = work_out_demand(count_people(make_town(neighbourhoods=[], places=[])), Settings(visitors=100))
    assert demand.setting_off().sum() == 0 and "No homes" in demand.warnings[0]


def test_impossible_crowds_are_pointed_out():
    people = count_people(make_town())
    assert work_out_demand(people, Settings(visitors=0, work_in=0)).warnings == []
    assert "times the visitors" in work_out_demand(people, Settings(visitors=500)).warnings[0]


def test_another_kind_of_day_can_be_used():
    quiet_day = DayType("quiet", "Quiet day", [p for p in WEEKDAY.purposes if p.id in ("shopping", "leisure")])
    demand = work_out_demand(count_people(make_town()), Settings(), quiet_day)
    assert set(demand.outings) == {"shopping", "leisure"} and demand.setting_off().sum() > 0


def test_the_report_adds_up():
    demand = work_out_demand(count_people(make_town()), Settings())
    report = summarise(demand)
    assert sum(report["trips_by_hour"]) == pytest.approx(report["trips"], abs=24)
    zone = describe_zone(demand, report["neighbourhoods"][0]["zone"])
    assert zone["residents"] == report["neighbourhoods"][0]["residents"]
    assert sum(c["people"] for c in zone["going"]["zones"]) == pytest.approx(zone["going"]["people"], abs=6)


# ---------------------------------------------------------------- the server

@pytest.fixture
def page(tmp_path):
    storage.save_location(make_town(), tmp_path)
    return create_app(tmp_path).test_client()


def test_settings_are_kept_even_after_downloading_again(page, tmp_path):
    page.put("/api/locations/test/settings", json={"visitors": 300})
    changed = page.get("/api/locations/test/demand").json
    assert changed["coming_and_going"]["visitors"]["percent"] == 300
    assert changed["coming_and_going"]["work_in"]["automatic"]
    storage.write_location("test", make_town(), tmp_path)
    assert page.get("/api/locations/test/demand").json["coming_and_going"]["visitors"]["percent"] == 300


def test_deleting_a_location_deletes_its_settings(page, tmp_path):
    page.put("/api/locations/test/settings", json={"visitors": 300})
    page.delete("/api/locations/test")
    assert list((tmp_path / "settings").iterdir()) == []


@pytest.mark.parametrize("settings", [{"visitors": 501}, {"work_in": -1}, {"leaving": "lots"}, {"visitors": True}, []])
def test_impossible_settings_are_refused(page, settings):
    assert page.put("/api/locations/test/settings", json=settings).status_code == 400


def test_missing_things_are_explained(page, tmp_path):
    assert page.get("/api/locations/nowhere/demand").status_code == 404
    assert page.get("/api/locations/test/demand/zones/999").status_code == 400
    storage.save_location(make_town(name="Old", format=1), tmp_path)
    assert "Download this location again" in page.get("/api/locations/old/demand").json["error"]
