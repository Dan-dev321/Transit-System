"""Tests for stops, routes, finding the way along roads, and timetables."""
import itertools
import random

import pytest

from tests.test_demand import make_town
from transit import lines, modes, storage
from transit.geometry import distance_m
from transit.lines import Pathfinders, trace
from transit.location import Place, Road, Stop
from transit.modes import BUS, Mode
from transit.network import (
    COLORS, LOOP, Detour, Network, NetworkStop, Route, Shift, find_mistakes, match_partners, move_stop, other_way_round, real_stops, stop_at, tidy,
)
from transit.network_report import describe_network
from transit.road_paths import Pace, Path, Piece, Position, RoadPaths
from transit.vehicles import VehicleType
from web.server import create_app

BUS_PACE = Pace(80, BUS.share_of_limit)
NORTH, EAST = 1 / 111_195, 1 / 67_460       # one metre, in degrees


def at(east, north):
    return 52.65 + north * NORTH, -7.25 + east * EAST


def road(start, end, places, one_way=False, speed=50, name=""):
    a, b = places[start], places[end]
    return Road(start, end, [a, b], round(distance_m(a, b), 1), "residential", speed, one_way, name)


# A grid of streets 200 m apart, numbered by row and column:
#   20 - 21 - 22
#   |    |    |
#   10 - 11 - 12
#   |    |    |
#    0 -  1 -  2
CORNERS = {10 * row + column: at(200 * column, 200 * row) for row in range(3) for column in range(3)}
STREETS = [(0, 1), (1, 2), (10, 11), (11, 12), (20, 21), (21, 22), (0, 10), (10, 20), (1, 11), (11, 21), (2, 12), (12, 22)]


def grid(one_way=(), **changes):
    names = {(0, 1): "South Street", (1, 2): "South Street"}
    roads = [road(a, b, CORNERS, (a, b) in one_way, name=names.get((a, b), "")) for a, b in STREETS]
    return make_town(roads=roads, places=[], neighbourhoods=[], **changes)


def stop(stop_id, east, north, name=None):
    return NetworkStop(stop_id, name or stop_id, *at(east, north))


def network_of(*stops, routes):
    return Network("Test", list(stops), routes)


def route(route_id, stops, shifts=None, vehicle="large", first=360, last=1380, every=15, **options):
    """A route with one shift, unless there is a list of them."""
    return Route(route_id, route_id, COLORS[0], stops=stops, shifts=shifts or [Shift(vehicle, first, last, every=every)], **options)


def count_shared(network):
    """How many stops are used by more than one route."""
    return sum(1 for s in network.stops if sum(s.id in r.stops for r in network.routes) > 1)


def metres(legs):
    return sum(leg.metres for leg in legs)


# ---------------------------------------------------------------- finding the way

def test_a_point_is_moved_to_the_nearest_road():
    assert distance_m(RoadPaths(grid()).nearest(at(100, 30)), at(100, 0)) < 1


def test_the_quickest_way_is_found():
    """Compare with trying every possible order of junctions on small random maps."""
    random.seed(4)
    for _ in range(25):
        places = {i: at(random.uniform(0, 1000), random.uniform(0, 1000)) for i in range(6)}
        pairs = {(i, i + 1) for i in range(5)} | {tuple(random.sample(range(6), 2)) for _ in range(5)}
        roads = [road(a, b, places, speed=random.choice([30, 50, 80])) for a, b in pairs]
        finder = RoadPaths(make_town(roads=roads))
        seconds = {}
        for r in roads:
            for key in ((r.start, r.end), (r.end, r.start)):
                seconds[key] = min(seconds.get(key, 1e9), r.length_m * 3.6 / (min(r.speed_kph, 80) * BUS.share_of_limit))
        best = min(sum(seconds.get(step, 1e9) for step in zip(way, way[1:]))
                   for size in range(5) for middle in itertools.permutations(range(1, 5), size) for way in [(0, *middle, 5)])

        def at_junction(j):
            return [Position(i, 0.0 if r.start == j else r.length_m) for i, r in enumerate(finder.roads) if j in (r.start, r.end)]
        assert finder.find(at_junction(0), at_junction(5), BUS_PACE).seconds == pytest.approx(best, rel=0.001)


def test_one_way_streets_send_the_way_back_another_way():
    network = network_of(stop("a", 50, 0), stop("b", 350, 0), routes=[route("1", ["a", "b"])])
    finders = Pathfinders(grid(one_way=[(0, 1), (1, 2)]))
    line = trace(network.routes[0], network, finders)[0]
    assert metres(line.out) == pytest.approx(300, abs=1)
    # Onwards to the corner, up and along the next street, and round again: 50 + 200 + 400 + 200 + 50.
    assert metres(line.back) == pytest.approx(900, abs=1)


def test_a_stop_can_be_served_from_both_sides_of_a_dual_carriageway():
    places = {1: at(0, 0), 2: at(400, 0), 3: at(400, 15), 4: at(0, 15)}
    roads = [road(1, 2, places, True), road(2, 3, places), road(3, 4, places, True), road(4, 1, places)]
    network = network_of(stop("a", 100, 0), stop("b", 300, 0), routes=[route("1", ["a", "b"])])
    line = trace(network.routes[0], network, Pathfinders(make_town(roads=roads)))[0]
    assert metres(line.out) == pytest.approx(200, abs=1) and metres(line.back) == pytest.approx(200, abs=1)


def test_buses_do_not_turn_round_in_the_road():
    """After calling at b, going on to c should be round the block, not a turn in the road."""
    finder = RoadPaths(grid())
    b, c = finder.positions(at(100, 0), True), finder.positions(at(0, 100), True)
    eastwards = Piece(b[0].road, 0, b[0].along)
    assert finder.find(b, c, BUS_PACE).metres == pytest.approx(200, abs=1)
    assert finder.find(b, c, BUS_PACE, arrived_by=eastwards).pieces[0].forwards == eastwards.forwards


def test_roads_that_lead_nowhere_are_left_out():
    places = {**CORNERS, 99: at(1000, 0), 98: at(2000, 0), 97: at(2200, 0)}
    town = grid()
    trap = road(2, 99, places, one_way=True)            # a bus could enter but never leave
    island = road(98, 97, places)
    town.roads += [trap, island]
    finder = RoadPaths(town)
    assert len(finder.roads) == len(STREETS)


# ---------------------------------------------------------------- routes

def test_a_detour_is_followed_both_ways():
    stops = [stop("a", 50, 0), stop("b", 350, 0)]
    dragged = route("1", ["a", "b"], detours=[Detour("a", "b", [at(200, 200)])])
    line = trace(dragged, network_of(*stops, routes=[dragged]), Pathfinders(grid()))[0]
    # Up one street and down the next, because it can't turn round at the top.
    assert metres(line.out) == pytest.approx(800, abs=5) and metres(line.back) == pytest.approx(800, abs=5)


def test_a_loop_returns_to_its_first_stop():
    stops = [stop("a", 100, 0), stop("b", 200, 100), stop("c", 0, 100)]
    loop = route("1", ["a", "b", "c"], shape=LOOP)
    line = trace(loop, network_of(*stops, routes=[loop]), Pathfinders(grid()))[0]
    assert [(leg.start, leg.end) for leg in line.out] == [("a", "b"), ("b", "c"), ("c", "a")]
    assert line.back == [] and line.timetable.minutes_back == 0


def test_timetable():
    network = network_of(stop("a", 0, 0), stop("b", 400, 0), routes=[route("1", ["a", "b"], first=360, last=420, every=5)])
    timetable = trace(network.routes[0], network, Pathfinders(grid()))[0].timetable
    one_way = (400 * 3.6 / (50 * 0.7) + 30) / 60
    assert timetable.minutes_out == pytest.approx(one_way, rel=0.01)
    assert timetable.round_trip_min == pytest.approx(2 * one_way + 10, rel=0.01)       # two 5-minute breaks
    assert timetable.vehicles == 3          # 12.4 minutes, with one every 5
    assert timetable.departures == 13       # 6:00, 6:05 ... 7:00
    assert timetable.km_per_day == pytest.approx(13 * 0.8, rel=0.01)


def test_a_different_number_of_buses_through_the_day():
    shifts = [Shift("large", 360, 600, count=3), Shift("large", 600, 960, count=2), Shift("large", 1000, 1100, every=30)]
    network = network_of(stop("a", 0, 0), stop("b", 400, 0), routes=[route("1", ["a", "b"], shifts=shifts)])
    timetable = trace(network.routes[0], network, Pathfinders(grid()))[0].timetable
    morning, middle, evening = timetable.spells         # the round trip is 12.4 minutes
    assert (morning.every, morning.vehicles, middle.every, middle.vehicles) == (5, 3, 7, 2)
    assert (evening.every, evening.vehicles, evening.times) == (30, 1, [1000, 1030, 1060, 1090])
    assert morning.times[-1] == 595 and middle.times[0] == 600      # they don't both leave at 10:00
    assert timetable.vehicles == 3 and timetable.departures == len(timetable.times)
    assert find_mistakes(network) == []


def test_a_route_with_fewer_than_two_stops_is_allowed():
    for stops in ([], ["a"]):
        network = network_of(stop("a", 0, 0), routes=[route("1", stops)])
        timetable = trace(network.routes[0], network, Pathfinders(grid()))[0].timetable
        assert (timetable.vehicles, timetable.km_per_day) == (0, 0)


def test_two_types_of_bus_on_one_route():
    shifts = [Shift("large", 360, 1380, every=30), Shift("small", 420, 570, every=30)]
    network = network_of(stop("a", 0, 0), stop("b", 400, 0), routes=[route("1", ["a", "b"], shifts=shifts)])
    large, small = trace(network.routes[0], network, Pathfinders(grid()))
    assert (large.vehicle.id, small.vehicle.id) == ("large", "small")
    # The extra ones leave halfway between the others, not beside them.
    assert small.timetable.times == [435, 465, 495, 525, 555]
    drawn = describe_network(network, Pathfinders(grid()))["lines"]
    assert len(drawn) == 1 and drawn[0]["vehicles"] == 2 and [shift["first"] for shift in drawn[0]["shifts"]] == [360, 435]


def test_extra_buses_of_the_same_type_are_added_up():
    shifts = [Shift("large", 360, 1380, every=10), Shift("large", 480, 540, every=10)]
    network = network_of(stop("a", 0, 0), stop("b", 400, 0), routes=[route("1", ["a", "b"], shifts=shifts)])
    (line,) = trace(network.routes[0], network, Pathfinders(grid()))
    needed = dict(line.timetable.departing)
    assert needed[360] == 2 and needed[500] == needed[505] == line.timetable.vehicles == 4      # a round trip is 12.4 minutes


# ---------------------------------------------------------------- the same loop the other way round

def pair_of_loops():
    stops = [stop(name, 100 * i, 0) for i, name in enumerate("abcd")]
    one = route("1", list("abcd"), shape=LOOP, detours=[Detour("a", "b", [at(50, 100), at(60, 100)])], partner="2")
    back, detours = other_way_round(one)
    two = route("2", back, shape=LOOP, detours=detours, partner="1", every=40)
    return network_of(*stops, routes=[one, two])


def test_partner_loops_mirror_each_other():
    before = pair_of_loops()
    one, two = before.routes
    assert two.stops == list("adcb") and two.detours == [Detour("b", "a", [at(60, 100), at(50, 100)])]
    assert other_way_round(two) == (one.stops, one.detours)
    assert match_partners(before, before) == before

    # Whichever is changed, the other follows. Its buses don't.
    changed = pair_of_loops()
    changed.routes[1].stops = list("adb")
    one, two = match_partners(changed, before).routes
    assert one.stops == list("abd") and two.stops == list("adb") and (one.shifts[0].every, two.shifts[0].every) == (15, 40)
    changed = pair_of_loops()
    changed.routes[0].stops, changed.routes[0].detours = list("abc"), []
    one, two = match_partners(changed, before).routes
    assert two.stops == list("acb") and two.detours == []


def test_partners_part_when_one_is_deleted_or_stops_being_a_loop():
    before, alone, straight = pair_of_loops(), pair_of_loops(), pair_of_loops()
    del alone.routes[1]
    assert match_partners(alone, before).routes[0].partner is None
    straight.routes[0].shape = "there_and_back"
    one, two = match_partners(straight, before).routes
    assert one.partner is two.partner is None and two.shape == LOOP and two.stops == list("adcb")


# ---------------------------------------------------------------- sharing stops

def test_a_click_near_a_stop_uses_that_stop():
    network = network_of(stop("s1", 100, 0), routes=[route("1", ["s1"])])
    town = grid()
    assert stop_at(network, town, at(125, 5), at(125, 0)).id == "s1"
    new = stop_at(network, town, at(190, 0), at(190, 0))
    assert new.id == "s2" and new.name == "South Street"


def test_stops_get_different_names_and_landmarks_come_first():
    town = grid()
    network = network_of(stop("s1", 10, 0, "South Street"), routes=[route("1", ["s1"])])
    assert stop_at(network, town, at(300, 0), at(300, 0)).name == "South Street 2"
    town.places.append(Place(*at(300, 40), "health", "amenity=hospital", False, "City Hospital", landmark=1))
    assert stop_at(network, town, at(300, 0), at(300, 0)).name == "City Hospital"
    town.stops.append(Stop(*at(300, 60), "train", "Central"))
    assert stop_at(network, town, at(300, 0), at(300, 0)).name == "Central station"


def test_the_two_sides_of_a_real_stop_become_one():
    town = grid(stops=[Stop(*at(100, 5), "bus", "Castle"), Stop(*at(160, -5), "bus", "Castle"),
                       Stop(*at(400, 5), "bus", "Castle"), Stop(*at(380, 0), "bus", "")])
    castle, other = real_stops(town)
    assert distance_m(castle.point, at(130, 0)) < 1 and other.name == "Castle"
    assert stop_at(Network("Empty"), town, at(115, 0), at(115, 0)).name == "Castle"


def test_moving_a_shared_stop_moves_it_for_every_route():
    network = network_of(stop("a", 0, 0), stop("b", 200, 0), stop("c", 200, 200),
                         routes=[route("1", ["a", "b"]), route("2", ["b", "c"])])
    moved = move_stop(network, "b", at(200, 100))
    assert distance_m(moved.stop("b").point, at(200, 100)) < 1
    assert sum("b" in r.stops for r in moved.routes) == 2 and count_shared(moved) == 1


def test_dropping_a_stop_onto_another_joins_them():
    network = network_of(stop("a", 0, 0), stop("b", 200, 0), stop("b2", 260, 0), stop("c", 400, 0),
                         routes=[route("1", ["a", "b"], detours=[Detour("a", "b", [at(100, 0)])]), route("2", ["b", "b2", "c"])])
    joined = move_stop(network, "b", at(250, 0))
    assert [r.stops for r in joined.routes] == [["a", "b2"], ["b2", "c"]]
    assert {s.id for s in joined.stops} == {"a", "b2", "c"} and count_shared(joined) == 1
    assert joined.routes[0].detours[0].end == "b2"
    assert find_mistakes(joined) == []


def test_unused_stops_and_detours_are_removed():
    leftover = route("1", ["a", "c"], detours=[Detour("a", "b", [at(0, 0)])])
    cleaned = tidy(network_of(stop("a", 0, 0), stop("b", 200, 0), stop("c", 400, 0), routes=[leftover]))
    assert [s.id for s in cleaned.stops] == ["a", "c"] and cleaned.routes[0].detours == []


# ---------------------------------------------------------------- drawing

def test_routes_on_the_same_road_are_drawn_side_by_side():
    stops = [stop("a", 0, 0), stop("b", 400, 0), stop("c", 0, 400), stop("d", 400, 400)]
    routes = [route("1", ["a", "b"]), route("2", ["b", "a"]), route("3", ["c", "d"])]
    drawn = describe_network(network_of(*stops, routes=routes), Pathfinders(grid()))["lines"]
    assert drawn[0]["side"] != drawn[1]["side"] and drawn[2]["side"] == 0
    assert [p["points"] for p in drawn[0]["pieces"]] == [p["points"] for p in drawn[1]["pieces"]][::-1]
    assert all(piece["both_ways"] for piece in drawn[0]["pieces"])


# ---------------------------------------------------------------- adding another kind of transport

def test_a_new_mode_only_needs_a_description_and_a_pathfinder(monkeypatch):
    """An underground line that runs straight between stops, ignoring the roads."""
    class Tunnels:
        def __init__(self, location):
            self.ends = []

        def nearest(self, point):
            return point

        def positions(self, point, only_nearest=False):
            return [point]

        def find(self, starts, ends, pace, arrived_by=None):
            self.ends.append((starts[0], ends[0]))
            length = distance_m(starts[0], ends[0])
            return Path((Piece(len(self.ends) - 1, 0, length),), length * 3.6 / pace.top_speed_kph, length)

        def ends_at(self, path):
            return self.ends[path.pieces[-1].road][1]

        def points(self, piece):
            line = list(self.ends[piece.road])
            return line if piece.forwards else line[::-1]

    tube = Mode("tube", "Tube", "train", "trains", "tunnels", share_of_limit=1, in_traffic=False)
    monkeypatch.setitem(modes.MODES, "tube", tube)
    monkeypatch.setitem(lines.PATHFINDERS, "tunnels", Tunnels)
    stops = [stop("a", 0, 0), stop("b", 200, 200), stop("c", 400, 0)]
    network = network_of(*stops, routes=[route("Bus", ["a", "b"]), route("Tube", ["b", "c"], vehicle="train")])
    network.garage.append(VehicleType("train", "Tube train", 300, 500, 0, 10, 1500, top_speed_kph=60, mode="tube"))
    assert find_mistakes(network) == [] and count_shared(network) == 1      # they share a stop
    bus, underground = describe_network(network, Pathfinders(grid()))["lines"]
    assert bus["metres_out"] == pytest.approx(400, abs=2) and underground["metres_out"] == pytest.approx(283, abs=2)
    assert underground["vehicles"] == 1


# ---------------------------------------------------------------- the server

@pytest.fixture
def page(tmp_path):
    storage.save_location(grid(), tmp_path)
    return create_app(tmp_path).test_client()


URL = "/api/locations/test/networks"


def test_making_changing_copying_and_deleting_networks(page, tmp_path):
    first = page.post(URL, json={"name": "Plan A"}).json["id"]
    a, b = (page.post(f"{URL}/{first}/stop-at", json=dict(zip(("lat", "lon"), at(x, 10)))).json for x in (50, 350))
    b["id"] = "s2"
    body = {"name": "Plan A", "stops": [a, b], "routes": [{"id": "r1", "name": "1", "color": COLORS[0], "stops": ["s1", "s2"]}]}
    saved = page.put(f"{URL}/{first}", json=body).json
    assert saved["lines"][0]["metres_out"] == pytest.approx(300, abs=2) and saved["network"]["routes"][0]["shifts"][0]["every"] == 15

    second = page.post(URL, json={"name": "Plan B", "copy_of": first}).json["id"]
    page.put(f"{URL}/{second}", json={"name": "Plan B", "stops": [], "routes": []})
    assert page.get(URL).json == [{"id": "plan-a", "name": "Plan A", "routes": 1}, {"id": "plan-b", "name": "Plan B", "routes": 0}]

    moved = page.post(f"{URL}/{first}/move-stop", json={"stop": "s2", "lat": at(250, 0)[0], "lon": at(250, 0)[1]}).json
    assert moved["lines"][0]["metres_out"] == pytest.approx(200, abs=2)
    assert page.delete(f"{URL}/{second}").status_code == 200 and len(page.get(URL).json) == 1
    page.delete("/api/locations/test")
    assert not (tmp_path / "networks" / "test").exists()


@pytest.mark.parametrize("change", [
    {"stops": ["s1", "s9"]}, {"stops": ["s1", "s1"]}, {"shape": "square"}, {"color": "red"}, {"surprise": 1}, {"shifts": []},
    *({"shifts": [{"vehicle": "large", "start": 360, "end": 600, "every": 10, **wrong}]} for wrong in (
        {"vehicle": "rocket"}, {"every": 0}, {"every": "often"}, {"start": 700}, {"end": 1900}, {"every": None}, {"count": 2}, {"count": 0, "every": None})),
])
def test_impossible_routes_are_refused(page, change):
    page.post(URL, json={"name": "Plan"})
    good = {"id": "r1", "name": "1", "color": COLORS[0], "stops": ["s1"]}
    body = {"name": "Plan", "stops": [{"id": "s1", "name": "A", "lat": 52.65, "lon": -7.25}], "routes": [good]}
    assert page.put(f"{URL}/plan", json=body).status_code == 200
    assert page.put(f"{URL}/plan", json={**body, "routes": [{**good, **change}]}).status_code == 400


def test_missing_networks_are_explained(page):
    assert page.get(f"{URL}/nowhere").status_code == 404
    assert page.get("/api/locations/nowhere/networks").status_code == 404
    assert page.post(URL, json={"name": " "}).status_code == 400
