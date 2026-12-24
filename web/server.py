"""The web server. It passes requests from the page to the transit package.

Each function below answers one address. There should be no transit logic here:
if a calculation is needed, it belongs in the transit package.
"""
import json

from flask import Flask, jsonify, request

from transit import area_size, openstreetmap, storage


class BadRequest(Exception):
    """The page sent something the server cannot use."""


def create_app(locations_folder=storage.LOCATIONS_FOLDER) -> Flask:
    app = Flask(__name__)

    @app.get("/")
    def home_page():
        return app.send_static_file("index.html")

    @app.get("/api/settings")
    def settings():
        return jsonify(min_radius_m=area_size.MIN_RADIUS_M,
                       max_radius_m=area_size.MAX_RADIUS_M,
                       large_radius_m=area_size.LARGE_RADIUS_M)

    # ------------------------------------------------ saved locations

    @app.get("/api/locations")
    def list_locations():
        summaries = []
        for location_id in storage.list_ids(locations_folder):
            path = locations_folder / f"{location_id}.json"
            saved = json.loads(path.read_text(encoding="utf-8"))
            summaries.append({"id": location_id, "name": saved["name"],
                              "radius_m": saved["radius_m"]})
        return jsonify(summaries)

    @app.get("/api/locations/<location_id>")
    def get_location(location_id):
        try:
            return jsonify(storage.load_location(location_id, locations_folder))
        except KeyError:
            return jsonify(error="That location is not saved on this computer."), 404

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

    # ------------------------------------------------ errors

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
