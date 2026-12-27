"""Tests for stations, tracks, and the trams and trains that use them."""
import math
from dataclasses import replace

import pytest

from tests.test_demand import place
from tests.test_network import URL, at, grid, network_of, page, route, stop      # noqa: F401 (page is a fixture)
from tests.test_passengers import town_with_buses
from tests.test_world import days_of, plan_for
from transit import storage
from transit.geometry import distance_m, path_length_m
from transit.lines import Pathfinders, trace
from transit.network import LOOP, OPEN, STREET, TUNNEL, Shift, Track, find_mistakes, move_stop, station_at, tidy
from transit.network_report import describe_network
from transit.passengers import count_passengers
from transit.settings import make_rules
from transit.tracks import Buildings, TrackPaths, along_streets, building_cost, curve, running_time
from transit.vehicles import usual_garage
from transit.world import HOUR, Film, World


def station(name, east, north):
    return replace(stop(name, east, north), station=True)


def railway(*tracks, routes=(), town=None):
    """Four stations in a row, 500 m apart."""
    network = network_of(*(station(name, 500 * i, 0) for i, name in enumerate("abcd")), routes=list(routes))
    network.tracks = list(tracks) or [Track("t1", "a", "b", kind=OPEN), Track("t2", "b", "c", kind=OPEN), Track("t3", "c", "d", kind=OPEN)]
    return network


def joined(sections):
    return [point for section in sections for point in section]


def paths_for(network, places=()):
    return Pathfinders(replace(grid(), places=list(places))).tracks(network)


# ---------------------------------------------------------------- curves

def test_a_curve_goes_through_every_point_without_corners():
    points = [at(0, 0), at(300, 200), at(600, 0), at(900, 50)]
    line = joined(curve(points))
    for point in points:
        assert min(distance_m(point, other) for other in line) < 0.01
    turns = []
    for a, b, c in zip(line, line[1:], line[2:]):
        first, second = (math.atan2(q[0] - p[0], (q[1] - p[1]) * math.cos(math.radians(p[0]))) for p, q in ((a, b), (b, c)))
        turns.append(abs((second - first + math.pi) % (2 * math.pi) - math.pi))
    assert max(turns) < math.radians(25)            # joining them with straight lines turns by 60 degrees or more
    assert path_length_m(points) < path_length_m(line) < 1.1 * path_length_m(points)
    assert curve(points[:2]) == [points[:2]]


def test_points_in_the_same_place_do_no_harm():
    assert all(math.isfinite(number) for point in joined(curve([at(0, 0), at(0, 0), at(100, 0), at(100, 0)])) for number in point)


# ---------------------------------------------------------------- buildings

def test_open_track_cannot_go_through_a_building_but_a_tunnel_can():
    shop = place("shop", "shop=mall", *at(240, -10), size=20)
    through, under, around = Track("t1", "a", "b", kind=OPEN), Track("t1", "a", "b", kind=TUNNEL), Track("t1", "a", "b", points=[at(250, 80)], kind=OPEN)
    assert [paths_for(railway(track), [shop]).problems[0] for track in (through, under, around)] == ["1 building in the way.", "", ""]
    # Nothing can use it, and it isn't paid for.
    network = railway(through, routes=[route("1", ["a", "b"], vehicle="overground")])
    finders = Pathfinders(replace(grid(), places=[shop]))
    (line,) = trace(network.routes[0], network, finders)
    assert "no track" in line.problem and line.out == []
    drawn = describe_network(network, finders)
    assert drawn["tracks"][0]["blocked_by"] and drawn["building_cost"]["km"][OPEN] == 0


# ---------------------------------------------------------------- streets

def test_street_track_follows_the_roads_even_when_it_is_dragged():
    town, start, end = grid(one_way=[(0, 1)]), at(0, 0), at(400, 400)
    streets = Pathfinders(town).streets
    for points, length in (([], 800), ([at(400, 0)], 800), ([at(0, 200), at(200, 0)], 1200)):
        sections = along_streets(streets, [start, *points, end])
        line = joined(sections)
        assert len(sections) == len(points) + 1 and path_length_m(line) == pytest.approx(length, abs=2)
        assert max(distance_m(point, streets.nearest(point)) for point in line) < 0.1
    # Going back along the same track is as easy, whichever way the traffic goes.
    assert not any(road.one_way for road in streets.roads) and any(road.one_way for road in town.roads)


def test_a_station_has_to_be_near_the_street():
    network = network_of(station("a", 0, 0), station("b", 200, 20), station("c", 200, 200), routes=[])
    network.tracks = [Track("t1", "a", "b"), Track("t2", "a", "c")]
    assert paths_for(network).problems == ["", ""]
    network.stops[2] = station("c", 50, 50)
    assert paths_for(network).problems == ["", "c is too far from a street."]


@pytest.mark.parametrize("vehicle, can_use", [("tram", [STREET]), ("overground", [STREET, OPEN]), ("tube", [STREET, OPEN, TUNNEL])])
def test_which_vehicles_can_use_which_tracks(vehicle, can_use):
    for kind in (STREET, OPEN, TUNNEL):
        network = network_of(station("a", 0, 0), station("b", 400, 0), routes=[route("1", ["a", "b"], vehicle=vehicle)])
        network.tracks = [Track("t1", "a", "b", kind=kind)]
        (line,) = trace(network.routes[0], network, Pathfinders(grid()))
        assert bool(line.out) == (kind in can_use) and bool(line.problem) == (kind not in can_use)
    if vehicle == "tram":
        assert line.problem.endswith("Trams can only run along streets.")


def test_streets_have_a_speed_limit():
    seconds = []
    for kind in (STREET, OPEN):
        network = network_of(station("a", 0, 0), station("b", 400, 0), routes=[route("1", ["a", "b"], vehicle="tube")])
        network.tracks = [Track("t1", "a", "b", kind=kind)]
        seconds.append(trace(network.routes[0], network, Pathfinders(grid()))[0].out[0].seconds)
    assert seconds[0] > seconds[1]


# ---------------------------------------------------------------- finding the way

def test_trains_take_the_shortest_way_and_can_run_through_stations():
    network = railway()
    network.tracks.append(Track("t4", "a", "d", points=[at(750, 900)], kind=OPEN))
    express = route("1", ["a", "d"], vehicle="tube")
    (line,) = trace(express, replace(network, routes=[express]), Pathfinders(grid()))
    assert [piece.road for path in line.out[0].paths for piece in path.pieces] == [0, 1, 2]
    assert line.out[0].metres == pytest.approx(1500, rel=0.001) and line.back[0].metres == pytest.approx(1500, rel=0.001)
    assert line.finder.points(line.back[0].paths[0].pieces[0])[0] == pytest.approx(network.stop("d").point)


def test_time_between_stations():
    assert running_time(1000, 20) == pytest.approx(1000 / 20 + 20)      # 20 seconds are lost to starting and stopping
    assert running_time(100, 20) == pytest.approx(20)                   # it only gets to 10 m/s
    assert running_time(400, 20) == pytest.approx(running_time(399.999, 20), abs=0.01)


def test_every_mode_can_share_a_street_track():
    network = network_of(*(station(name, 100 * i, 0) for i, name in enumerate("abcd")), routes=[route("Tram", ["a", "b", "c"], vehicle="tram"), route("Tube", ["a", "d"], vehicle="tube"),
                              route("Both", ["b", "d"], shifts=[Shift("tram", every=10), Shift("overground", 420, 570, every=20)])])
    network.tracks = [Track("t1", "a", "b"), Track("t2", "b", "c"), Track("t3", "c", "d")]
    assert find_mistakes(network) == []
    drawn = describe_network(network, Pathfinders(grid()))["lines"]
    assert [line["problem"] for line in drawn] == [""] * 3 and len({line["side"] for line in drawn}) == 3
    network.routes[2].shifts[1].vehicle = "large"
    assert "both buses" in find_mistakes(network)[0]


# ---------------------------------------------------------------- stations

def test_stations_stay_without_a_route_and_buses_can_share_them():
    network = network_of(stop("s1", 100, 0), stop("s2", 300, 0), routes=[route("1", ["s1", "s2"])])
    new = station_at(network, grid(), at(130, 5))
    assert new.id == "s1" and new.station                               # the bus stop close by becomes one
    alone = station_at(network, grid(), at(100, 150))
    assert alone.id == "s3" and (alone.lat, alone.lon) == pytest.approx(at(100, 150), abs=1e-5)      # not moved to a road
    network.stops.append(alone)
    assert "s3" in {s.id for s in tidy(network).stops}


def test_moving_and_joining_stations_takes_the_tracks_along():
    moved = move_stop(railway(), "b", at(500, 200))
    assert describe_network(moved, Pathfinders(grid()))["tracks"][0]["metres"] == pytest.approx(math.hypot(500, 200), abs=2)
    joined = move_stop(railway(), "b", at(1005, 0))                     # onto c, so the track between them goes
    assert [(track.start, track.end) for track in joined.tracks] == [("a", "c"), ("c", "d")]


# ---------------------------------------------------------------- money

def test_what_it_costs_to_build():
    network = railway(Track("t1", "a", "b", kind=OPEN), Track("t2", "b", "c", kind=TUNNEL), Track("t3", "c", "d", kind=TUNNEL))
    rules = make_rules({"track_price": 10, "tunnel_price": 100, "station_price": 1, "underground_station_price": 50})
    cost = building_cost(paths_for(network), rules)
    # a and b can be reached above ground. c and d can't.
    assert (cost["stations"], cost["underground_stations"]) == (2, 2)
    assert cost["total"] == pytest.approx(0.5 * 10 + 1.0 * 100 + 2 * 1 + 2 * 50, rel=0.001)


def test_electric_vehicles_pay_for_power_not_fuel():
    tram = next(vehicle for vehicle in usual_garage() if vehicle.id == "tram")
    assert tram.cost_per_km(make_rules({"power_price": 0.5, "fuel_price": 9})) == pytest.approx(4 * 0.5 + tram.repairs_per_km)


# ---------------------------------------------------------------- running

def tram_town(vehicle="tram", kind=STREET, **options):
    town, network = town_with_buses(every=10, vehicle=vehicle, **options)
    network.stops = [replace(s, station=True) for s in network.stops]
    a, b, c = (s.id for s in network.stops)
    network.tracks = [Track("t1", a, b, kind=kind), Track("t2", b, c, kind=kind)]
    # The homes and shops in this town are right on the line, so leave their outlines out.
    town.places = [replace(p, is_building=False) for p in town.places]
    return town, network


@pytest.mark.parametrize("shape", ["there_and_back", LOOP])
def test_trams_carry_people_and_agree_with_the_forecast(shape):
    town, network = tram_town(shape=shape)
    plan = plan_for(town, network)
    expected = count_passengers(plan.forecast.demand, network, plan.forecast.lines, town, plan.rules)
    days = [day for day in days_of(World(plan, seed=3), 13)[1:] if day.kind == "Weekday"]
    assert expected.riders > 0
    assert sum(day.journeys for day in days) / len(days) == pytest.approx(expected.riders, rel=0.06)
    assert sum(day.cost for day in days) / len(days) == pytest.approx(sum(use.cost for use in expected.lines), rel=0.02)


def test_the_page_is_told_what_is_underground():
    for kind in (STREET, OPEN, TUNNEL):
        town, network = tram_town("tube", kind)
        world = World(plan_for(town, network), seed=1)
        world.film = Film()
        world.advance(9 * HOUR)
        assert {(hop["under"], hop["mode"]) for hop in world.film.hops} == {(kind == TUNNEL, "underground")}


def test_more_doors_mean_shorter_stops():
    late = []
    for doors in (1, 20):
        town, network = tram_town("tube")
        town.neighbourhoods[0].homes = 8000
        network.routes[0].shifts[0].every = 60
        next(v for v in network.garage if v.id == "tube").doors = doors
        world = World(plan_for(town, network), seed=1)
        world.film = Film()
        world.advance(18 * HOUR)
        late.append(sum(hop["late"] for hop in world.film.hops))
    assert late[0] > late[1]


# ---------------------------------------------------------------- the server

def test_building_a_railway_on_the_page(page, tmp_path):
    page.post(URL, json={"name": "Plan"})
    one = page.post(f"{URL}/plan/stop-at", json=dict(zip(("lat", "lon"), at(50, 150))) | {"station": "open"}).json
    two = {**page.post(f"{URL}/plan/stop-at", json=dict(zip(("lat", "lon"), at(350, 150))) | {"station": "open"}).json, "id": "s2"}
    track = {"id": "t1", "start": one["id"], "end": "s2", "points": [at(200, 180)], "kind": "tunnel"}
    body = {"name": "Plan", "stops": [one, two], "routes": [], "tracks": [track]}
    saved = page.put(f"{URL}/plan", json=body).json
    assert len(saved["network"]["stops"]) == 2 and len(saved["tracks"][0]["middles"]) == 2 and saved["building_cost"]["total"] > 100
    assert storage.load_network("test", "plan", tmp_path).tracks[0].points == [list(at(200, 180))]

    # A line can be drawn along it, and then the track can't be taken away.
    tram = {"id": "r1", "name": "Tram", "color": "#1f6fb5", "stops": [one["id"], "s2"], "shifts": [{"vehicle": "tube", "start": 360, "end": 1380, "every": 10}]}
    assert page.put(f"{URL}/plan", json={**body, "routes": [tram]}).status_code == 200
    refused = page.put(f"{URL}/plan", json={**body, "routes": [tram], "tracks": []})
    assert refused.status_code == 400 and "no track it can use" in refused.json["error"]
    assert page.get(f"{URL}/plan/passengers").status_code == 200 and page.get(f"{URL}/plan/world").status_code == 200

    # A station for street track goes in the street, and stays there when it is moved.
    beside = page.post(f"{URL}/plan/stop-at", json=dict(zip(("lat", "lon"), at(260, 12))) | {"station": "street"}).json
    assert (beside["lat"], beside["lon"]) == pytest.approx(at(260, 0), abs=1e-5)

    # So do the points it is dragged through.
    dragged = page.put(f"{URL}/plan", json={**body, "tracks": [{**track, "kind": "street", "points": [at(260, 30)]}]}).json
    assert dragged["network"]["tracks"][0]["points"][0] == pytest.approx(at(260, 0), abs=1e-5)
    page.put(f"{URL}/plan", json=body)

    # Prices are settings like any other.
    page.put("/api/locations/test/settings", json={"changed": {"tunnel_price": 0, "underground_station_price": 1}})
    assert page.get(f"{URL}/plan").json["building_cost"]["total"] == pytest.approx(2)


@pytest.mark.parametrize("wrong", [{"end": "s9"}, {"kind": "bridge"}, {"points": [[1]]}, {"points": [[95, 0]]}, {"surprise": 1}])
def test_impossible_tracks_are_refused(page, wrong):
    page.post(URL, json={"name": "Plan"})
    stops = [{"id": f"s{i}", "name": str(i), "lat": 52.65, "lon": -7.25 + i / 100, "station": True} for i in (1, 2)]
    track = {"id": "t1", "start": "s1", "end": "s2", "points": [], **wrong}
    assert page.put(f"{URL}/plan", json={"name": "Plan", "stops": stops, "routes": [], "tracks": [track]}).status_code == 400

