"""Tests for who uses a network."""
import numpy as np
import pytest

from tests.test_demand import homes, make_town, place
from tests.test_network import at, grid, network_of, route, stop
from transit import assumptions as guess
from transit import storage
from transit.choices import driving_time, share_using_transit, walking_time
from transit.coming_and_going import Settings
from transit.demand import count_people, work_out_demand
from transit.journeys import Journeys, Service, _choose_routes, make_services
from transit.lines import Pathfinders, trace
from transit.location import Road, Stop
from transit.network import LOOP
from transit.passengers import count_passengers, departures_in_hour, running_costs
from transit.settings import make_rules
from web.server import create_app

FAR = 10_000        # stops this many metres apart can't be walked between


def journeys(services, departures, stops):
    return Journeys(services, departures, np.array([[FAR * i, 0.0] for i in range(stops)]))


def line_of(stops, minutes=10.0, number=0, is_loop=False):
    return Service(number, False, stops, [minutes] * (len(stops) if is_loop else len(stops) - 1), is_loop)


def one_trip(stops, start, end, people=100.0):
    trips = np.zeros((stops, stops))
    trips[start, end] = people
    return trips


# ---------------------------------------------------------------- waiting and choosing buses

def test_the_wait_is_half_the_gap_between_buses():
    network = journeys([line_of([0, 1])], [6], 2)       # one every 10 minutes
    assert network.time[0, 1] == pytest.approx(5 * guess.WAITING_FEELS + guess.BOARDING_FEELS_MIN + 10)
    assert np.isinf(network.time[1, 0]) and np.isinf(network.time[0, 0])


def test_two_routes_going_the_same_way_halve_the_wait():
    network = journeys([line_of([0, 1]), line_of([0, 1], number=1)], [6, 6], 2)
    assert network.time[0, 1] == pytest.approx(2.5 * guess.WAITING_FEELS + guess.BOARDING_FEELS_MIN + 10)
    loads = network.load(one_trip(2, 0, 1), lines=2)
    assert loads.boarding_line == pytest.approx([50, 50]) and loads.waiting_min == pytest.approx(250)


def test_a_much_slower_bus_is_not_worth_catching():
    options, every_10 = np.array([[10.0], [60.0]]), np.array([0.1, 0.1])
    time, shares, wait = _choose_routes(options, every_10)
    assert shares[:, 0] == pytest.approx([1, 0]) and wait[0] == pytest.approx(5)
    # A slightly slower one is, because it means waiting less.
    time, shares, wait = _choose_routes(np.array([[10.0], [14.0]]), every_10)
    assert shares[:, 0] == pytest.approx([0.5, 0.5]) and time[0] == pytest.approx(2.5 * guess.WAITING_FEELS + 12)


def test_people_change_buses_when_they_have_to():
    network = journeys([line_of([0, 1]), line_of([1, 2], number=1)], [6, 6], 3)
    loads = network.load(one_trip(3, 0, 2), lines=2)
    assert loads.boarding == pytest.approx([100, 100, 0]) and loads.getting_off == pytest.approx([0, 100, 100])
    assert loads.riding_min == pytest.approx(100 * 20)
    assert network.time[0, 2] == pytest.approx(network.time[0, 1] + network.time[1, 2])


def test_people_stay_on_when_the_bus_goes_all_the_way():
    loads = journeys([line_of([0, 1, 2])], [6], 3).load(one_trip(3, 0, 2), lines=1)
    assert loads.boarding.sum() == pytest.approx(100) and loads.on_board[0][:2] == pytest.approx([100, 100])


def test_people_can_ride_past_the_first_stop_of_a_loop():
    loads = journeys([line_of([0, 1, 2], is_loop=True)], [6], 3).load(one_trip(3, 2, 1), lines=1)
    assert loads.on_board[0] == pytest.approx([100, 0, 100]) and loads.getting_off == pytest.approx([0, 100, 0])


def test_people_walk_between_close_stops_to_change():
    positions = np.array([[0.0, 0], [FAR, 0], [FAR + 150, 0], [2 * FAR, 0]])
    network = Journeys([line_of([0, 1]), line_of([2, 3], number=1)], [6, 6], positions)
    loads = network.load(one_trip(4, 0, 3), lines=2)
    assert loads.boarding == pytest.approx([100, 0, 100, 0])


def test_nobody_is_lost_in_a_tangled_network():
    rng = np.random.default_rng(1)
    services = [line_of(list(rng.permutation(12)[:5]), minutes=float(rng.uniform(2, 9)), number=i, is_loop=i % 3 == 0) for i in range(9)]
    network = journeys(services, list(rng.integers(1, 8, 9)), 12)
    people = np.where(np.isfinite(network.time), rng.uniform(0, 50, (12, 12)), 0)
    loads = network.load(people, lines=9)
    assert loads.boarding.sum() == pytest.approx(loads.getting_off.sum())
    assert loads.boarding.sum() >= people.sum()
    felt = (loads.waiting_min * guess.WAITING_FEELS + loads.riding_min + loads.boarding.sum() * guess.BOARDING_FEELS_MIN)
    # What people experience adds up to what they were told to expect.
    assert felt == pytest.approx((np.where(people > 0, network.time, 0) * people).sum(), rel=0.001)


# ---------------------------------------------------------------- choosing how to travel

def test_quicker_transport_wins_more_people_but_never_everyone():
    distances = np.full((1, 1), 3000.0)
    shares = [share_using_transit(np.full((1, 1), t), distances, np.full((1, 1), 0.7))[0, 0] for t in (5.0, 20.0, 60.0, np.inf)]
    assert 1 > shares[0] > shares[1] > shares[2] > shares[3] == 0


def test_people_without_a_car_use_it_more():
    time, distances = np.full((1, 1), 20.0), np.full((1, 1), 3000.0)
    assert share_using_transit(time, distances, np.zeros((1, 1))) > share_using_transit(time, distances, np.ones((1, 1)))


def test_short_trips_are_quicker_on_foot():
    short, long = np.array(150.0), np.array(4000.0)
    assert walking_time(short) < driving_time(short) and walking_time(long) > driving_time(long)


# ---------------------------------------------------------------- a whole town

def town_with_buses(every=15, stops=None, stations=(), **options):
    """Homes in the north, offices and shops in the south, and one road between them."""
    town = make_town(
        neighbourhoods=[homes("North", 52.664, 800)],
        places=[place("office", "building=office", 52.640, size=100), place("shop", "shop=mall", 52.641, size=80)],
        roads=[Road(1, 2, [(52.638, -7.25), (52.666, -7.25)], 3113, "primary", 50, False, "Main Road"),
               Road(2, -1, [(52.666, -7.25), (52.668, -7.25)], 222, "primary", 50, False, "Main Road")],
        stops=list(stations))
    middle = stops or [stop("a", 0, 1550), stop("b", 0, 0), stop("c", 0, -1050)]
    network = network_of(*middle, routes=[route("1", [s.id for s in middle], every=every, **options)])
    return town, network


def result_for(town, network, can_drive=70, settings=Settings(visitors=0)):
    lines = [trace(r, network, Pathfinders(town)) for r in network.routes]
    return count_passengers(work_out_demand(count_people(town), settings), network, lines, town, make_rules({"can_drive": can_drive}))


def test_some_people_take_the_bus():
    result = result_for(*town_with_buses())
    assert 0.05 * result.could_switch < result.riders < 0.6 * result.could_switch
    assert sum(result.riders_by_purpose.values()) == pytest.approx(result.riders)
    assert result.lines[0].boardings == pytest.approx(result.stop_boardings.sum())
    assert result.riders_from.sum() == pytest.approx(result.riders)
    assert result.vehicles_each == pytest.approx(1)
    assert result.riders_by_hour[8] > result.riders_by_hour[21]        # busier in the rush hour


def test_what_makes_a_bus_popular():
    usual = result_for(*town_with_buses()).riders
    assert result_for(*town_with_buses(every=5)).riders > usual > result_for(*town_with_buses(every=60)).riders
    assert result_for(*town_with_buses(), can_drive=20).riders > usual


def test_nobody_rides_when_no_buses_run():
    result = result_for(*town_with_buses(first=600, last=720))
    assert {hour for hour in range(24) if result.riders_by_hour[hour] > 0} == {10, 11, 12}


def test_stops_that_are_too_far_away_are_useless():
    town, network = town_with_buses(stops=[stop("a", 0, 0), stop("b", 0, -1050)])
    result = result_for(town, network)
    assert result.walk_from_homes[0] > guess.LONGEST_WALK_MIN
    # Only people already in the south can use it.
    north = max(range(len(result.trips_from)), key=lambda i: count_people(town).zones[i].residents)
    assert result.riders_from[north] == 0


def test_an_empty_network_has_no_passengers():
    town, _ = town_with_buses()
    result = result_for(town, network_of(routes=[]))
    assert result.riders == 0 and np.isinf(result.walk_from_homes).all() and result.trips > 0


def test_people_arriving_by_train_may_take_a_bus_but_drivers_do_not():
    everyone_visits = Settings(visitors=200, work_in=0, leaving=0)
    by_road = result_for(*town_with_buses(), settings=everyone_visits)
    assert by_road.riders_by_purpose["visiting"] == 0
    by_train = result_for(*town_with_buses(stations=[Stop(*at(100, 1500), "train", "North")]), settings=everyone_visits)
    assert by_train.riders_by_purpose["visiting"] > 0


def test_full_buses_are_pointed_out():
    town, network = town_with_buses(every=60)
    town.neighbourhoods[0].homes = 20_000
    town.places = [place("office", "building=office", 52.640, size=600)]
    assert "too full around 08:00" in result_for(town, network).warnings[0]


def test_departures_are_counted_in_each_hour_even_after_midnight():
    network = network_of(stop("a", 0, 0), stop("b", 400, 0), routes=[route("1", ["a", "b"], first=390, last=1470, every=20)])
    line = trace(network.routes[0], network, Pathfinders(grid()))
    counts = [departures_in_hour(line, hour) for hour in range(24)]
    assert counts[6] == 2 and counts[7] == 3 and counts[0] == 2 and counts[3] == 0 and sum(counts) == 55


def test_running_cost():
    network = network_of(stop("a", 0, 0), stop("b", 400, 0), routes=[route("1", ["a", "b"], first=360, last=420, every=5)])
    line = trace(network.routes[0], network, Pathfinders(grid()))
    # 35 litres for 100 km at €1.70, and €0.60 a km for repairs.
    expected = 13 * 12.37 / 60 * 45 + 10.4 * (0.35 * 1.70 + 0.60) + 3 * 120
    assert sum(running_costs(line).values()) == pytest.approx(expected, rel=0.01)


def test_loops_and_both_directions_become_services():
    stops = [stop("a", 100, 0), stop("b", 200, 100), stop("c", 0, 100)]
    network = network_of(*stops, routes=[route("1", ["a", "b", "c"], shape=LOOP), route("2", ["a", "b"])])
    lines = [trace(r, network, Pathfinders(grid())) for r in network.routes]
    loop, out, back = make_services(lines, {"a": 0, "b": 1, "c": 2})
    assert loop.stops == [0, 1, 2] and loop.is_loop and loop.after(2) == 0
    assert out.stops == [0, 1] and back.stops == [1, 0] and back.going_back


# ---------------------------------------------------------------- the server

def test_the_passengers_page(tmp_path):
    town, network = town_with_buses()
    storage.save_location(town, tmp_path)
    storage.add_network("test", network, tmp_path)
    page = create_app(tmp_path).test_client()
    address = "/api/locations/test/networks/test/passengers"
    first = page.get(address).json
    assert first["riders"] > 0 and first["income"] > 0 and first["easy_walk_percent"] == 100
    assert first["loads"] and first["lines"]["1"]["boardings"] == first["boardings"]
    page.put("/api/locations/test/settings", json={"visitors": 50})
    page.put("/api/locations/test/settings", json={"changed": {"can_drive": 10}})
    assert page.get(address).json["riders"] > first["riders"]
    # Changing one setting leaves the others alone.
    assert page.get("/api/locations/test/demand").json["coming_and_going"]["visitors"]["percent"] == 50
    assert page.put("/api/locations/test/settings", json={"changed": {"can_drive": 101}}).status_code == 400
