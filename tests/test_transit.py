"""Tests for the transit package. Run them with:  python -m pytest"""
import pytest

from transit import openstreetmap, storage
from transit.area_size import assess_size
from transit.geometry import distance_m, polygon_area_m2
from transit.land_use import categorise
from transit.location import Location
from transit.osm_parser import buses_allowed, parse_places, parse_roads, parse_speed_kph
from tests import sample_osm as town


# ---------------------------------------------------------------- geometry

def test_one_degree_of_latitude_is_about_111_km():
    assert distance_m((52, -7), (53, -7)) == pytest.approx(111_195, rel=0.001)


def test_a_degree_of_longitude_is_half_as_long_at_60_degrees_north():
    assert distance_m((60, 0), (60, 1)) == pytest.approx(111_195 / 2, rel=0.001)


def test_distance_works_across_the_180_degree_line():
    assert distance_m((0, 179.999), (0, -179.999)) == pytest.approx(222, abs=1)


def test_area_of_a_100_m_square():
    side = 100 / 111_195
    square = [(0, 0), (0, side), (side, side), (side, 0)]
    assert polygon_area_m2(square) == pytest.approx(10_000, rel=0.001)
    assert polygon_area_m2(square[::-1]) == pytest.approx(10_000, rel=0.001)


# ---------------------------------------------------------------- roads

def find_roads(*ways):
    return parse_roads(list(ways), town.CENTRE, town.RADIUS_M)


def test_roads_are_split_where_they_meet():
    roads = find_roads(town.MAIN_STREET, town.SIDE_STREET, town.FOOTPATH)
    assert [(r.start, r.end) for r in roads] == [(1, 2), (2, 3), (2, 4)]


def test_road_details():
    main, _, side = find_roads(town.MAIN_STREET, town.SIDE_STREET)
    assert main.one_way and main.name == "Main Street"
    assert main.speed_kph == pytest.approx(48.3)
    assert main.length_m == pytest.approx(135, abs=1)
    assert not side.one_way and side.speed_kph == 30


def test_one_way_against_the_drawn_direction_is_turned_round():
    road, = find_roads(town.way([1, 3], highway="primary", oneway="-1"))
    assert road.one_way and (road.start, road.end) == (3, 1)
    assert road.points[0] == town.NODES[3]


def test_roundabouts_are_one_way_and_contraflow_bus_lanes_are_not():
    roundabout, = find_roads(town.way([1, 3], highway="primary", junction="roundabout"))
    bus_lane, = find_roads(town.way([1, 3], highway="primary", oneway="yes", oneway__bus="no"))
    assert roundabout.one_way
    assert not bus_lane.one_way


def test_roads_outside_the_circle_are_dropped():
    assert parse_roads([town.MAIN_STREET], (52.70, -7.25), 1000) == []


@pytest.mark.parametrize("tags, allowed", [
    ({"highway": "residential"}, True),
    ({"highway": "footway"}, False),
    ({"highway": "residential", "access": "private"}, False),
    ({"highway": "tertiary", "motor_vehicle": "no", "bus": "yes"}, True),
])
def test_buses_allowed(tags, allowed):
    assert buses_allowed(tags) is allowed


@pytest.mark.parametrize("text, speed", [("50", 50), ("30 mph", 48.3), ("none", 30), (None, 30), ("0", 30)])
def test_speed_limits(text, speed):
    assert parse_speed_kph(text, "residential") == pytest.approx(speed)


# ---------------------------------------------------------------- places

def test_places_inside_the_circle():
    house, school, cafe = parse_places(town.ELEMENTS, town.CENTRE, town.RADIUS_M)
    assert (house.category, house.tag, house.levels) == ("home", "building=house", 2)
    assert house.area_m2 == pytest.approx(22.24 * 13.49, rel=0.01)
    assert (school.category, school.name, school.is_building) == ("education", "St Test's", True)
    assert (cafe.category, cafe.area_m2, cafe.is_building) == ("leisure", None, False)


@pytest.mark.parametrize("tags, expected", [
    ({"building": "yes"}, ("unknown", "building=yes")),
    ({"building": "retail", "shop": "vacant"}, None),
    ({"building": "retail", "shop": "books"}, ("shop", "shop=books")),
    ({"building": "garage"}, None),
    ({"amenity": "bench"}, None),
    ({}, None),
])
def test_categorise(tags, expected):
    assert categorise(tags) == expected


# ---------------------------------------------------------------- size, storage, Kilkenny

@pytest.mark.parametrize("places, level", [(10_000, "fine"), (80_000, "slow"), (300_000, "very-slow")])
def test_size_warning(places, level):
    assert assess_size(roads=1000, places=places)["level"] == level


def test_saving_and_loading_gives_the_same_location(tmp_path):
    roads = parse_roads(town.ELEMENTS, town.CENTRE, town.RADIUS_M)
    places = parse_places(town.ELEMENTS, town.CENTRE, town.RADIUS_M)
    original = Location("東京 / Test", 52.65, -7.25, 1000, "test", "2026-12-24", roads, places)
    first, second = storage.save_location(original, tmp_path), storage.save_location(original, tmp_path)
    assert first != second      # never overwrites

    loaded = storage.load_location(first, tmp_path)
    assert loaded.places == original.places
    assert [tuple(p) for p in loaded.roads[0].points] == original.roads[0].points


def test_only_saved_ids_can_be_loaded(tmp_path):
    with pytest.raises(KeyError):
        storage.load_location("../secrets", tmp_path)


def test_kilkenny_example_is_complete():
    kilkenny = storage.load_location("kilkenny")
    assert len(kilkenny.roads) == 2190
    assert len(kilkenny.places) == 12670
    assert sum(road.one_way for road in kilkenny.roads) == 400


# ---------------------------------------------------------------- OpenStreetMap (pretend answers)

class FakeResponse:
    def __init__(self, body, status_code=200):
        self.body, self.status_code, self.ok = body, status_code, status_code < 400

    def json(self):
        return self.body


def pretend_answer(monkeypatch, body, status_code=200):
    sent = []

    def fake_request(method, url, **options):
        sent.append(options)
        return FakeResponse(body, status_code)

    monkeypatch.setattr(openstreetmap.requests, "request", fake_request)
    return sent


def test_download_location(monkeypatch):
    sent = pretend_answer(monkeypatch, {"elements": town.ELEMENTS})
    location = openstreetmap.download_location("Test", *town.CENTRE, 1000)
    assert (len(location.roads), len(location.places)) == (3, 3)
    assert "TransitSystem" in sent[0]["headers"]["User-Agent"]
    assert "(around:1000,52.650000,-7.250000)" in sent[0]["data"]["data"]


def test_count_features(monkeypatch):
    counts = [{"type": "count", "id": 0, "tags": {"total": "12"}}, {"type": "count", "id": 0, "tags": {"total": "345"}}]
    pretend_answer(monkeypatch, {"elements": counts})
    assert openstreetmap.count_features(*town.CENTRE, 1000) == {"roads": 12, "places": 345}


@pytest.mark.parametrize("body, status, message", [
    ({}, 429, "busy"),
    ({}, 406, "406"),
    ({"elements": [], "remark": "runtime error: Query timed out"}, 200, "too big"),
    ({"elements": []}, 200, "no roads"),
])
def test_problems_are_explained(monkeypatch, body, status, message):
    pretend_answer(monkeypatch, body, status)
    with pytest.raises(openstreetmap.OpenStreetMapError, match=message):
        openstreetmap.download_location("Test", *town.CENTRE, 1000)
