"""The web server. It passes requests from the page to the transit package.

Each function below answers one address. There should be no transit logic here:
if a calculation is needed, it belongs in the transit package.
"""
import mimetypes

from flask import Flask, jsonify, request, send_file

from transit import area_size, openstreetmap, storage
from transit.location import FORMAT

# Must match VERSION in static/js/api.js. If an old copy of this server is still running
# after an update, the page notices the difference and says so.
VERSION = 4

# Some Windows computers have these set wrongly, and browsers then refuse to run them.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")


class BadRequest(Exception):
    """The page sent something the server cannot use."""


def create_app(locations_folder=storage.LOCATIONS_FOLDER) -> Flask:
    app = Flask(__name__)

    @app.get("/")
    def home_page():
        return app.send_static_file("index.html")

    @app.get("/api/settings")
    def settings():
        return jsonify(version=VERSION, location_format=FORMAT,
                       min_radius_m=area_size.MIN_RADIUS_M,
                       max_radius_m=area_size.MAX_RADIUS_M,
                       large_radius_m=area_size.LARGE_RADIUS_M)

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
