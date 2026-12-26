"""Tests for the transit package. Run them with:  python -m pytest"""
import pytest

from transit import openstreetmap, storage
from transit.area_size import assess_size
from transit.coast import sea_shapes
from transit.geometry import clip_line_to_circle, distance_m, is_inside_polygon, polygon_area_m2
from transit.land_use import categorise
from transit.location import FORMAT, Location, Place, Road, Scenery
from transit.neighbourhoods import group_homes
from transit.osm_parser import buses_allowed, parse_places, parse_roads, parse_scenery, parse_speed_kph
from transit.surroundings import choose_landmarks, fill_in_purposes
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


def test_a_line_through_the_circle_is_cut_at_both_edges():
    line = [(52.60, -7.25), (52.70, -7.25)]
    part, = clip_line_to_circle(line, town.CENTRE, 1000)
    assert [distance_m(town.CENTRE, point) for point in part] == pytest.approx([1000, 1000])


def test_a_line_that_leaves_and_returns_gives_two_parts():
    line = [(52.65, -7.25), (52.67, -7.25), (52.67, -7.249), (52.65, -7.249)]
    first, second = clip_line_to_circle(line, town.CENTRE, 1000)
    assert first[0] == line[0] and second[-1] == line[-1]


def test_a_line_inside_is_unchanged_and_one_outside_disappears():
    inside, outside = [(52.65, -7.25), (52.651, -7.25), (52.651, -7.249)], [(52.7, -7.3), (52.7, -7.2)]
    assert clip_line_to_circle(inside, town.CENTRE, 1000) == [inside]
    assert clip_line_to_circle(outside, town.CENTRE, 1000) == []


def test_inside_polygon():
    square = [(0, 0), (0, 1), (1, 1), (1, 0)]
    assert is_inside_polygon((0.5, 0.5), square)
    assert not is_inside_polygon((0.5, 1.5), square)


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


def test_a_road_cut_at_the_circle_gets_a_new_end():
    roads = parse_roads([town.MAIN_STREET, town.SIDE_STREET], town.CENTRE, 100)
    assert all(distance_m(town.CENTRE, point) <= 100.1 for road in roads for point in road.points)
    ends = [(road.start, road.end) for road in roads]
    assert ends == [(-1, 2), (2, -2), (2, -3)]      # all still meet at junction 2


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
    house, school, cafe = parse_places(town.ELEMENTS[:8], town.CENTRE, town.RADIUS_M)
    assert (house.category, house.tag, house.levels) == ("home", "building=house", 2)
    assert house.area_m2 == pytest.approx(22.24 * 13.49, rel=0.01)
    assert (school.category, school.name, school.is_building) == ("education", "St Test's", True)
    assert len(house.outline) == 5 and cafe.outline is None
    assert (cafe.category, cafe.area_m2, cafe.is_building) == ("leisure", None, False)


def test_scenery():
    pond, river = parse_scenery(town.ELEMENTS, town.CENTRE, town.RADIUS_M)
    assert pond.kind == "water"
    edge, island = pond.shapes
    assert edge[0] == edge[-1] and len(edge) == 5       # the two halves were joined
    assert river.kind == "river"
    assert distance_m(town.CENTRE, river.shapes[0][0]) == pytest.approx(1000)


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
    original = Location("東京 / Test", 52.65, -7.25, 1000, "test", "2026-12-24", roads=roads, places=places)
    first, second = storage.save_location(original, tmp_path), storage.save_location(original, tmp_path)
    assert first != second      # never overwrites

    loaded = storage.load_location(first, tmp_path)
    assert [(p.name, p.area_m2) for p in loaded.places] == [(p.name, p.area_m2) for p in original.places]
    assert [tuple(p) for p in loaded.roads[0].points] == original.roads[0].points


def test_only_saved_ids_can_be_loaded(tmp_path):
    with pytest.raises(KeyError):
        storage.load_location("../secrets", tmp_path)


def test_files_from_older_versions_still_open(tmp_path):
    (tmp_path / "old.json").write_text(
        '{"name":"Old","lat":1,"lon":2,"radius_m":3,"source":"","saved_on":"","roads":[],"places":[]}')
    old = storage.load_location("old", tmp_path)
    assert old.format < FORMAT and old.neighbourhoods == []


# ---------------------------------------------------------------- working things out

def test_an_undescribed_building_takes_the_purpose_of_what_is_inside():
    places = fill_in_purposes(parse_places([town.ARCADE, *town.SHOPS], town.CENTRE, town.RADIUS_M), [])
    assert places[0].category == "shop" and places[0].guessed


def test_an_undescribed_building_takes_the_purpose_of_its_area():
    area = Scenery("industry-area", [[(52.65, -7.25), (52.65, -7.24), (52.66, -7.24), (52.66, -7.25)]])
    building, = fill_in_purposes(parse_places([town.ARCADE], town.CENTRE, town.RADIUS_M), [area])
    assert building.category == "industry"


def test_each_landmark_is_marked_once():
    grounds = Place(52.65, -7.25, "education", "amenity=school", False, "St Test's", area_m2=5000)
    block = Place(52.6501, -7.25, "education", "amenity=school", True, "St Test's", area_m2=300)
    choose_landmarks([block, grounds])
    assert (grounds.landmark, block.landmark) == (2, None)


def home(east_m, north_m):
    return Place(52.65 + north_m / 111_195, -7.25 + east_m / 67_460, "home", "building=house", True)


def test_homes_are_grouped_by_street_and_by_distance():
    def road(name, north_m):
        points = [(52.65 + north_m / 111_195, -7.26), (52.65 + north_m / 111_195, -7.24)]
        return Road(1, 2, points, 1350, "residential", 30, False, name)

    first_street = [home(x * 15, 10) for x in range(10)]
    same_street_far_away = [home(500 + x * 15, 10) for x in range(8)]
    second_street = [home(x * 15, 50) for x in range(7)]
    shop = Place(52.65, -7.25, "shop", "shop=books", False)

    groups, others = group_homes([*first_street, *same_street_far_away, *second_street, shop],
                                 [road("First Street", 0), road("Second Street", 60)], town.CENTRE)
    assert sorted((g.name, g.homes) for g in groups) == [
        ("First Street", 8), ("First Street", 10), ("Second Street", 7)]
    assert others == [shop]


def test_a_home_on_its_own_joins_the_nearest_group():
    groups, _ = group_homes([home(x * 15, 0) for x in range(10)] + [home(250, 0)], [], town.CENTRE)
    assert [group.homes for group in groups] == [11]


# ---------------------------------------------------------------- the sea

@pytest.mark.parametrize("coast, sea_is_north", [
    ([(52.65, -7.30), (52.65, -7.20)], False),      # going east: land on the left is north
    ([(52.65, -7.20), (52.65, -7.30)], True),
])
def test_the_sea_is_on_the_right_of_the_coast(coast, sea_is_north):
    (sea,), = sea_shapes([coast], town.CENTRE, 1000)
    assert is_inside_polygon((52.655, -7.25), sea) == sea_is_north
    assert is_inside_polygon((52.645, -7.25), sea) != sea_is_north
    assert polygon_area_m2(sea) == pytest.approx(3.1416e6 / 2, rel=0.01)


def test_an_island_is_a_hole_in_the_sea():
    island = [(52.649, -7.251), (52.649, -7.249), (52.651, -7.249), (52.651, -7.251), (52.649, -7.251)]
    (sea, hole), = sea_shapes([island], town.CENTRE, 1000)
    assert hole == island and polygon_area_m2(sea) == pytest.approx(3.1416e6, rel=0.01)


def test_no_coast_means_no_sea():
    assert sea_shapes([], town.CENTRE, 1000) == []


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
    assert (len(location.roads), len(location.places), len(location.scenery)) == (3, 6, 2)
    assert [group.homes for group in location.neighbourhoods] == [1]
    assert [(stop.kind, stop.name) for stop in location.stops] == [("bus", "Main Street")]
    assert location.format == FORMAT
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
