"""Talk to OpenStreetMap's free public services.

  Nominatim  turns a name such as "Kilkenny" into a position on the map
  Overpass   returns the roads and buildings inside an area

Both are run by volunteers. docs/openstreetmap.md lists the rules this file follows.
"""
from datetime import date
from functools import lru_cache

import requests

from transit.land_use import AMENITIES, AREA_SCENERY, LEISURE_PLACES, LINE_SCENERY, VISITOR_PLACES
from transit.location import FORMAT, Location
from transit.neighbourhoods import group_homes
from transit.osm_parser import DEFAULT_SPEED_KPH, parse_places, parse_roads, parse_scenery, parse_stops
from transit.surroundings import choose_landmarks, fill_in_purposes

SEARCH_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# The services ask every app to say who it is.
HEADERS = {"User-Agent": "TransitSystem/1.0 (+https://github.com/Dan-dev321/Transit-System)"}

SEARCH_TIMEOUT_S = 15
OVERPASS_TIMEOUT_S = 180


class OpenStreetMapError(Exception):
    """Something went wrong; the message is written for the person using the app."""


@lru_cache(maxsize=100)     # remember answers, so repeating a search is not a new request
def search(text: str) -> list[dict]:
    """Find places by name. Returns up to five matches, best first."""
    response = _send("GET", SEARCH_URL, SEARCH_TIMEOUT_S,
                     params={"q": text, "format": "jsonv2", "limit": 5})
    return [
        {
            "name": match.get("name") or match["display_name"].split(",")[0],
            "full_name": match["display_name"],
            "lat": float(match["lat"]),
            "lon": float(match["lon"]),
        }
        for match in _read_json(response)
    ]


def count_features(lat: float, lon: float, radius_m: float) -> dict:
    """Ask how much is in an area without downloading it."""
    query = _build_query(lat, lon, radius_m, output="count", background=False)
    counts = [int(e["tags"]["total"]) for e in _ask_overpass(query) if e["type"] == "count"]
    if len(counts) != 2:
        raise OpenStreetMapError("OpenStreetMap sent an incomplete answer. Try again in a minute.")
    return {"roads": counts[0], "places": counts[1]}


def download_location(name: str, lat: float, lon: float, radius_m: float) -> Location:
    """Download everything inside a circle and turn it into a Location."""
    elements = _ask_overpass(_build_query(lat, lon, radius_m, output="body geom", background=True))
    # Something can match two searches, such as a park that is also a recreation ground.
    elements = list({(e["type"], e["id"]): e for e in elements}.values())
    roads = parse_roads(elements, (lat, lon), radius_m)
    if not roads:
        raise OpenStreetMapError("There are no roads here for buses to use. Pick somewhere else, or a larger radius.")
    scenery = parse_scenery(elements, (lat, lon), radius_m)
    places = fill_in_purposes(parse_places(elements, (lat, lon), radius_m), scenery)
    choose_landmarks(places)
    neighbourhoods, places = group_homes(places, roads, (lat, lon))
    return Location(
        name=name, lat=lat, lon=lon, radius_m=radius_m,
        source="OpenStreetMap", saved_on=date.today().isoformat(), format=FORMAT,
        roads=roads, neighbourhoods=neighbourhoods, places=places,
        stops=parse_stops(elements, (lat, lon), radius_m), scenery=scenery,
    )


def _build_query(lat: float, lon: float, radius_m: float, output: str, background: bool) -> str:
    """Write a request in Overpass's own query language.

    way = lines only; wr = ways and relations; nwr = nodes too; around = within a circle.
    Brackets group several searches together, and `out` sends back the results.
    """
    circle = f"(around:{radius_m:.0f},{lat:.6f},{lon:.6f})"
    road_kinds = "|".join(DEFAULT_SPEED_KPH)
    amenities = "|".join(AMENITIES)
    leisure = "|".join(LEISURE_PLACES)
    visitors = " ".join(f'nwr{circle}["{key}"="{value}"];' for key, value in VISITOR_PLACES)
    # Lines are searched as ways, because their relations can be a whole country long.
    areas = " ".join(f'wr{circle}["{key}"="{value}"];' for key, value in AREA_SCENERY)
    lines = " ".join(f'way{circle}["{key}"="{value}"];' for key, value in LINE_SCENERY)
    background_search = f"""
        (
          {areas}
          {lines}
          way{circle}["natural"="coastline"];
          nwr{circle}["railway"~"^(station|halt|tram_stop)$"];
          node{circle}["highway"="bus_stop"];
        );
        out {output};
    """
    return f"""
        [out:json][timeout:{OVERPASS_TIMEOUT_S}];
        way{circle}["highway"~"^({road_kinds})$"];
        out {output};
        (
          nwr{circle}["building"];
          nwr{circle}["shop"];
          nwr{circle}["office"];
          nwr{circle}["amenity"~"^({amenities})$"];
          nwr{circle}["leisure"~"^({leisure})$"];
          {visitors}
        );
        out {output};
        {background_search if background else ""}
    """


def _ask_overpass(query: str) -> list[dict]:
    # Wait slightly longer than Overpass does, so its own error message reaches us.
    answer = _read_json(_send("POST", OVERPASS_URL, OVERPASS_TIMEOUT_S + 20, data={"data": query}))

    # Overpass can report success but add a "remark" saying it ran out of time.
    if "error" in answer.get("remark", ""):
        raise OpenStreetMapError("This area is too big for OpenStreetMap to send in one go. Try a smaller radius.")
    return answer["elements"]


def _send(method: str, url: str, timeout_s: float, **options) -> requests.Response:
    try:
        response = requests.request(method, url, headers=HEADERS, timeout=timeout_s, **options)
    except requests.Timeout:
        raise OpenStreetMapError("OpenStreetMap took too long to answer. Try again, or use a smaller radius.")
    except requests.RequestException:
        raise OpenStreetMapError("Could not reach OpenStreetMap. Check your internet connection.")

    if response.status_code in (429, 504):
        raise OpenStreetMapError("OpenStreetMap is busy. Wait a minute, then try again.")
    if not response.ok:
        raise OpenStreetMapError(f"OpenStreetMap refused the request (error {response.status_code}).")
    return response


def _read_json(response: requests.Response):
    try:
        return response.json()
    except ValueError:
        raise OpenStreetMapError("OpenStreetMap sent an answer the app could not read. Try again in a minute.")
