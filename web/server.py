"""The web server. It passes requests from the page to the transit package.

Each function below answers one address. There should be no transit logic here:
if a calculation is needed, it belongs in the transit package.
"""
import mimetypes
from dataclasses import asdict
from functools import lru_cache

from flask import Flask, jsonify, request, send_file

from transit import area_size, calendar as diary, openstreetmap, settings as rulebook, storage
from transit.coming_and_going import MOST_PERCENT, Settings
from transit.day_types import WEEKDAY
from transit.demand import count_people, work_out_demand
from transit.demand_report import describe_zone, summarise
from transit.lines import Pathfinders, trace_network
from transit.live_plan import DAY, LivePlan
from transit.location import FORMAT
from transit.network import STREET, Network, find_mistakes, match_partners, move_stop, station_at, stop_at, tidy
from transit.network_report import describe_network
from transit.passengers import count_passengers
from transit.passengers_report import describe_passengers
from transit.tracks import onto_streets
from transit.vehicles import usual_garage
from web.worlds import Worlds

# Must match VERSION in static/js/api.js. If an old copy of this server is still running
# after an update, the page notices the difference and says so.
VERSION = 16

MOST_SECONDS = DAY       # the furthest the live world can move in one request

# Some Windows computers have these set wrongly, and browsers then refuse to run them.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")


class BadRequest(Exception):
    """The page sent something the server cannot use."""


def create_app(locations_folder=storage.LOCATIONS_FOLDER) -> Flask:
    app = Flask(__name__)
    worlds = Worlds(locations_folder)

    @app.get("/")
    def home_page():
        return app.send_static_file("index.html")

    @app.get("/api/settings")
    def settings():
        return jsonify(version=VERSION, location_format=FORMAT,
                       min_radius_m=area_size.MIN_RADIUS_M,
                       max_radius_m=area_size.MAX_RADIUS_M,
                       large_radius_m=area_size.LARGE_RADIUS_M,
                       adjustable=[asdict(setting) for setting in rulebook.SETTINGS],
                       usual_garage=[asdict(vehicle) for vehicle in usual_garage()],
                       event_examples=diary.EVENT_EXAMPLES,
                       day_examples=[asdict(kind) for kind in diary.SPECIAL_EXAMPLES],
                       purposes=[{"id": purpose.id, "label": purpose.label} for purpose in WEEKDAY.purposes])

    # ------------------------------------------------ saved locations

    @app.get("/api/locations")
    def list_locations():
        return jsonify(storage.list_summaries(locations_folder))

    @app.get("/api/locations/<location_id>")
    def get_location(location_id):
        # The file is already in the form the page needs, so send it as it is.
        return send_file(storage.location_file(location_id, locations_folder), max_age=0)

    @app.delete("/api/locations/<location_id>")
    def delete_location(location_id):
        worlds.forget(location_id)
        storage.delete_location(location_id, locations_folder)
        return jsonify(id=location_id)

    # ------------------------------------------------ adding a location

    @app.get("/api/search")
    def search():
        text = request.args.get("text", "").strip()
        if not text:
            raise BadRequest("Type the name of a place to search for.")
        return jsonify(openstreetmap.search(text))

    @app.post("/api/check-size")
    def check_size():
        lat, lon, radius_m = _read_circle()
        counts = openstreetmap.count_features(lat, lon, radius_m)
        return jsonify(area_size.assess_size(**counts))

    @app.post("/api/locations")
    def add_location():
        lat, lon, radius_m = _read_circle()
        name = str(request.get_json().get("name", "")).strip()
        if not name:
            raise BadRequest("Give the location a name.")
        location = openstreetmap.download_location(name, lat, lon, radius_m)
        return jsonify(id=storage.save_location(location, locations_folder)), 201

    @app.post("/api/locations/<location_id>/download-again")
    def download_again(location_id):
        old = storage.load_location(location_id, locations_folder)
        new = openstreetmap.download_location(old.name, old.lat, old.lon, old.radius_m)
        storage.write_location(location_id, new, locations_folder)
        return jsonify(id=location_id)

    def last_changed(location_id):
        return storage.location_file(location_id, locations_folder).stat().st_mtime_ns

    # ------------------------------------------------ days and events

    @app.get("/api/locations/<location_id>/calendar")
    def get_calendar(location_id):
        storage.location_file(location_id, locations_folder)    # 404 if there is no such location
        return jsonify(storage.load_calendar(location_id, locations_folder))

    @app.put("/api/locations/<location_id>/calendar")
    def change_calendar(location_id):
        try:
            calendar = diary.read_calendar(_read_body())
            mistake = diary.find_mistake(calendar)
        except (KeyError, TypeError, ValueError, AttributeError):
            raise BadRequest("Those events could not be read.")
        if mistake:
            raise BadRequest(mistake)
        storage.save_calendar(location_id, calendar, locations_folder)
        return jsonify(calendar)

    # ------------------------------------------------ travel demand

    def current_rules(location_id, network=None):
        """Every setting, using this place's changes and this network's."""
        place = storage.load_settings(location_id, locations_folder).changed
        return rulebook.make_rules(place, network.settings if network else None)

    def current_demand(location_id):
        settings = storage.load_settings(location_id, locations_folder)
        rules = current_rules(location_id)
        people = _count_people(location_id, locations_folder, last_changed(location_id), rules.people_per_home, rules.homes_occupied)
        return work_out_demand(people, settings, rules=rules)

    @app.get("/api/locations/<location_id>/settings")
    def get_place_settings(location_id):
        storage.location_file(location_id, locations_folder)    # 404 if there is no such location
        return jsonify(asdict(storage.load_settings(location_id, locations_folder)))

    @app.put("/api/locations/<location_id>/settings")
    def change_place_settings(location_id):
        old = storage.load_settings(location_id, locations_folder)
        new = _read_place_settings(old)
        storage.save_settings(location_id, new, locations_folder)
        return jsonify(asdict(new))

    @app.get("/api/locations/<location_id>/demand")
    def get_demand(location_id):
        return jsonify(summarise(current_demand(location_id)))

    @app.get("/api/locations/<location_id>/demand/zones/<int:number>")
    def get_zone(location_id, number):
        demand = current_demand(location_id)
        if number >= len(demand.people.zones):
            raise BadRequest("That area is not on the map.")
        return jsonify(describe_zone(demand, number))

    # ------------------------------------------------ networks

    def pathfinders(location_id):
        return _make_pathfinders(location_id, locations_folder, last_changed(location_id))

    def save_and_describe(location_id, network_id, network):
        before = storage.load_network(location_id, network_id, locations_folder)
        finders = pathfinders(location_id)
        network = onto_streets(tidy(match_partners(network, before)), finders.streets)
        network.settings = rulebook.without_defaults(network.settings)
        description = describe_network(network, finders, current_rules(location_id, network))
        _check_every_way(description, before, finders)
        storage.save_network(location_id, network_id, network, locations_folder)
        return jsonify(description)

    @app.get("/api/locations/<location_id>/networks")
    def list_networks(location_id):
        storage.location_file(location_id, locations_folder)    # 404 if there is no such location
        return jsonify(storage.list_networks(location_id, locations_folder))

    @app.post("/api/locations/<location_id>/networks")
    def add_network(location_id):
        body = _read_body()
        name = str(body.get("name", "")).strip()[:60]
        if not name:
            raise BadRequest("Give the network a name.")
        network = Network(name)
        if body.get("copy_of"):
            network = storage.load_network(location_id, str(body["copy_of"]), locations_folder)
            network.name = name
        return jsonify(id=storage.add_network(location_id, network, locations_folder)), 201

    @app.get("/api/locations/<location_id>/networks/<network_id>")
    def get_network(location_id, network_id):
        network = storage.load_network(location_id, network_id, locations_folder)
        return jsonify(describe_network(network, pathfinders(location_id), current_rules(location_id, network)))

    @app.put("/api/locations/<location_id>/networks/<network_id>")
    def change_network(location_id, network_id):
        try:
            network = storage.read_network(_read_body())
            mistakes = find_mistakes(network)
        except (KeyError, TypeError, ValueError, AttributeError):
            raise BadRequest("That network could not be read.")
        if mistakes:
            raise BadRequest(mistakes[0])
        return save_and_describe(location_id, network_id, network)

    @app.get("/api/locations/<location_id>/networks/<network_id>/passengers")
    def get_passengers(location_id, network_id):
        network = storage.load_network(location_id, network_id, locations_folder)
        finders, demand = pathfinders(location_id), current_demand(location_id)
        rules = current_rules(location_id, network)
        lines = trace_network(network, finders, rules)
        result = count_passengers(demand, network, lines, finders.location, rules)
        return jsonify(network={"stops": network.stops},
                       **describe_passengers(result, demand, network, lines, rules))

    # ------------------------------------------------ the live world

    def make_live_plan(location_id, network_id):
        network = storage.load_network(location_id, network_id, locations_folder)
        finders, rules = pathfinders(location_id), current_rules(location_id, network)
        lines = trace_network(network, finders, rules)
        return LivePlan(network, lines, current_demand(location_id), finders, rules,
                        storage.load_calendar(location_id, locations_folder))

    @app.get("/api/locations/<location_id>/networks/<network_id>/world")
    def get_world(location_id, network_id):
        return jsonify(worlds.now(location_id, network_id, make_live_plan))

    @app.post("/api/locations/<location_id>/networks/<network_id>/world/advance")
    def advance_world(location_id, network_id):
        body = _read_body()
        seconds, known = body.get("seconds"), body.get("shapes_known", 0)
        if not rulebook.is_number(seconds) or not 0 < seconds <= MOST_SECONDS or not isinstance(known, int) or known < 0:
            raise BadRequest("The clock can only move forward by up to a day at a time.")
        return jsonify(worlds.advance(location_id, network_id, make_live_plan, seconds, known, skip=bool(body.get("skip"))))

    @app.get("/api/locations/<location_id>/networks/<network_id>/world/look")
    def look_closer(location_id, network_id):
        return jsonify(worlds.look(location_id, network_id, request.args.get("stop"), request.args.get("vehicle", type=int)))

    @app.delete("/api/locations/<location_id>/networks/<network_id>/world")
    def restart_world(location_id, network_id):
        worlds.forget(location_id, network_id)
        storage.delete_world(location_id, network_id, locations_folder)
        return jsonify(worlds.now(location_id, network_id, make_live_plan))

    @app.delete("/api/locations/<location_id>/networks/<network_id>")
    def delete_network(location_id, network_id):
        worlds.forget(location_id, network_id)
        storage.delete_network(location_id, network_id, locations_folder)
        return jsonify(id=network_id)

    @app.post("/api/locations/<location_id>/networks/<network_id>/stop-at")
    def find_stop(location_id, network_id):
        """The stop to use for a click on the map. It isn't saved until a route uses it."""
        network = storage.load_network(location_id, network_id, locations_folder)
        finders = pathfinders(location_id)
        point = _read_point()
        kind = _read_body().get("station")
        if kind:                    # the kind of track that is being laid there
            return jsonify(station_at(network, finders.location, finders["roads"].nearest(point) if kind == STREET else point))
        stop = stop_at(network, finders.location, point, finders["roads"].nearest(point))
        return jsonify(stop)

    @app.post("/api/locations/<location_id>/networks/<network_id>/move-stop")
    def change_stop_position(location_id, network_id):
        network = storage.load_network(location_id, network_id, locations_folder)
        stop_id = _read_body().get("stop")
        if stop_id not in {stop.id for stop in network.stops}:
            raise BadRequest("That stop is not in this network.")
        point = _read_point()
        in_street = any(track.kind == STREET and stop_id in (track.start, track.end) for track in network.tracks)
        if in_street or not network.stop(stop_id).station:          # other stations can be anywhere
            point = pathfinders(location_id)["roads"].nearest(point)
        return save_and_describe(location_id, network_id, move_stop(network, stop_id, point))

    # ------------------------------------------------ errors

    @app.errorhandler(KeyError)
    def location_not_found(error):
        return jsonify(error="That location is not saved on this computer."), 404

    @app.errorhandler(BadRequest)
    def bad_request(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(openstreetmap.OpenStreetMapError)
    def openstreetmap_failed(error):
        return jsonify(error=str(error)), 502

    return app


# These two are remembered until the file changes, because reading a large location is slow.

@lru_cache(maxsize=3)
def _count_people(location_id: str, folder, last_changed: int, people_per_home: float, homes_occupied: float):
    return count_people(_load_up_to_date(location_id, folder), people_per_home=people_per_home, homes_occupied=homes_occupied)


@lru_cache(maxsize=3)
def _make_pathfinders(location_id: str, folder, last_changed: int) -> Pathfinders:
    return Pathfinders(_load_up_to_date(location_id, folder))


def _load_up_to_date(location_id: str, folder):
    location = storage.load_location(location_id, folder)
    if location.format != FORMAT:
        raise BadRequest("Download this location again first. It was saved by an older version.")
    return location


def _read_body() -> dict:
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise BadRequest("The page sent something that could not be read.")
    return body


def _check_every_way(description: dict, before: Network, finders: Pathfinders) -> None:
    """Refuse a change that would leave a line without a track to follow."""
    broken = {line["route"]: line["problem"] for line in description["lines"] if line["problem"]}
    if broken:
        # Downloading a location again can block a track, and it must still be possible to mend that.
        already = {line["route"] for line in describe_network(before, finders)["lines"] if line["problem"]}
        for route in broken.keys() - already:
            name = next(r["name"] for r in description["network"]["routes"] if r["id"] == route)
            raise BadRequest(f"{name} couldn't run like that. {broken[route]}")


def _read_point() -> tuple[float, float]:
    body = _read_body()
    try:
        lat, lon = float(body["lat"]), float(body["lon"])
    except (KeyError, TypeError, ValueError):
        raise BadRequest("Choose a point on the map.")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise BadRequest("That point is not on the map.")
    return lat, lon


def _read_place_settings(old: Settings) -> Settings:
    """Read the settings that belong to a place. Any left out stay as they were.

    For the three percentages, None means "estimate for me". The rest are in `changed`.
    """
    body = _read_body()
    flows = {}
    for name, most in MOST_PERCENT.items():
        value = body.get(name, getattr(old, name))
        if value is not None and not (rulebook.is_number(value) and 0 <= value <= most):
            raise BadRequest(f"Choose a percentage from 0 to {most}.")
        flows[name] = value
    changed = body.get("changed", old.changed)
    if not isinstance(changed, dict):
        raise BadRequest("Send the settings as names and numbers.")
    mistake = rulebook.find_mistake(changed, rulebook.PLACE)
    if mistake:
        raise BadRequest(mistake)
    return Settings(**flows, changed=rulebook.without_defaults(changed))


def _read_circle() -> tuple[float, float, float]:
    """Read and check the centre and radius sent by the page."""
    body = request.get_json(silent=True)
    try:
        lat, lon, radius_m = float(body["lat"]), float(body["lon"]), float(body["radius_m"])
    except (KeyError, TypeError, ValueError):
        raise BadRequest("Choose a point on the map and a radius.")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise BadRequest("That point is not on the map.")
    if not area_size.MIN_RADIUS_M <= radius_m <= area_size.MAX_RADIUS_M:
        raise BadRequest("That radius is outside the allowed range.")
    return lat, lon, radius_m
