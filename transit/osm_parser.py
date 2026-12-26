"""Turn OpenStreetMap's raw answer into the objects in location.py.

OpenStreetMap has three types of element:
  node      a single point
  way       a line or outline through several nodes, such as a road or building
  relation  a group of ways, such as a building with a courtyard
"""
from collections import Counter
from itertools import count

from transit.coast import sea_shapes
from transit.geometry import (
    Point, clip_line_to_circle, distance_m, path_length_m, polygon_area_m2,
)
from transit.land_use import AREA_SCENERY, LINE_SCENERY, categorise, scenery_kind, stop_kind
from transit.location import Place, Road, Scenery, Stop
from transit.osm_shapes import is_closed, lines_of, polygons_of

# Road types a bus could use, with a speed (km/h) for when no limit is recorded.
DEFAULT_SPEED_KPH = {
    "motorway": 100, "motorway_link": 60, "trunk": 80, "trunk_link": 50,
    "primary": 60, "primary_link": 50, "secondary": 50, "secondary_link": 40,
    "tertiary": 50, "tertiary_link": 40, "unclassified": 40, "residential": 30,
    "living_street": 15, "busway": 50,
}
KPH_PER_MPH = 1.609344


# ---------------------------------------------------------------- roads

def parse_roads(elements: list[dict], centre: Point, radius_m: float) -> list[Road]:
    """Build the road network, splitting every road wherever it meets another.

    One OpenStreetMap way can run the whole length of a street, past many side
    roads. Buses need to be able to turn at each of those, so we cut it there.
    Roads are also cut where they cross the edge of the circle.
    """
    ways = [e for e in elements if e["type"] == "way" and buses_allowed(e.get("tags", {}))]

    # A node used more than once is a place where roads meet.
    times_used = Counter(node for way in ways for node in way["nodes"])

    # Cutting at the circle makes road ends that OpenStreetMap has no id for.
    new_ids = count(-1, step=-1)

    roads = []
    for way in ways:
        nodes = way["nodes"]
        points = [(p["lat"], p["lon"]) for p in way["geometry"]]
        details = _road_details(way["tags"])

        piece_start = 0
        for i in range(1, len(nodes)):
            is_last = i == len(nodes) - 1
            if times_used[nodes[i]] > 1 or is_last:
                piece = points[piece_start:i + 1]
                for part in clip_line_to_circle(piece, centre, radius_m):
                    start = nodes[piece_start] if part[0] == piece[0] else next(new_ids)
                    end = nodes[i] if part[-1] == piece[-1] else next(new_ids)
                    roads.append(_make_road(start, end, part, details))
                piece_start = i
    return roads


def buses_allowed(tags: dict) -> bool:
    if tags.get("highway") not in DEFAULT_SPEED_KPH:
        return False
    if tags.get("bus") in ("yes", "designated") or tags.get("psv") in ("yes", "designated"):
        return True
    closed = ("no", "private")
    return tags.get("access") not in closed and tags.get("motor_vehicle") not in closed


def parse_speed_kph(maxspeed: str | None, road_kind: str) -> float:
    """Read a speed limit such as "50" or "30 mph"."""
    default = DEFAULT_SPEED_KPH[road_kind]
    if not maxspeed:
        return default
    number, _, unit = maxspeed.strip().partition(" ")
    try:
        speed = float(number)
    except ValueError:          # values such as "none" or "IE:urban"
        return default
    if speed <= 0:
        return default
    return round(speed * KPH_PER_MPH, 1) if unit == "mph" else speed


def _road_details(tags: dict) -> dict:
    kind = tags["highway"]
    oneway = tags.get("oneway")
    if oneway is None:
        # Motorways and roundabouts are one-way even when nobody has said so.
        one_way = kind == "motorway" or tags.get("junction") == "roundabout"
    else:
        one_way = oneway in ("yes", "true", "1", "-1")

    # Some one-way streets have a lane that lets buses go the other way.
    if tags.get("oneway:bus") == "no" or tags.get("oneway:psv") == "no":
        one_way = False

    return {
        "kind": kind,
        "speed_kph": parse_speed_kph(tags.get("maxspeed"), kind),
        "one_way": one_way,
        "name": tags.get("name", ""),
        "drawn_backwards": one_way and oneway == "-1",
    }


def _make_road(start: int, end: int, points: list[Point], details: dict) -> Road:
    details = dict(details)
    if details.pop("drawn_backwards"):
        start, end, points = end, start, points[::-1]
    return Road(start=start, end=end, points=points,
                length_m=round(path_length_m(points), 1), **details)


# ---------------------------------------------------------------- places

def parse_places(elements: list[dict], centre: Point, radius_m: float) -> list[Place]:
    """Build the list of homes, shops, schools and so on inside the circle."""
    places = []
    for element in elements:
        tags = element.get("tags", {})
        found = categorise(tags)
        if found is None:
            continue

        if element["type"] == "node":
            outlines, points = [], [(element["lat"], element["lon"])]
        else:
            lines = lines_of(element)
            outlines = [line for line in lines if is_closed(line)]
            points = [point for line in lines for point in line]
        if not points:
            continue
        lat, lon = _middle(points)
        if distance_m(centre, (lat, lon)) > radius_m:
            continue

        category, tag = found
        places.append(Place(
            lat=round(lat, 6), lon=round(lon, 6), category=category, tag=tag,
            is_building=tags.get("building", "no") != "no",
            name=tags.get("name", ""),
            area_m2=round(sum(map(polygon_area_m2, outlines)), 1) or None,
            levels=_read_number(tags.get("building:levels")),
            outline=max(outlines, key=polygon_area_m2, default=None),
        ))
    return places


def _middle(points: list[Point]) -> Point:
    """Centre of the box around the points."""
    lats, lons = zip(*points)
    return (min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2


def _read_number(text: str | None) -> float | None:
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- stops and scenery

def parse_stops(elements: list[dict], centre: Point, radius_m: float) -> list[Stop]:
    """Find the stations and stops that already exist."""
    stops = []
    for element in elements:
        tags = element.get("tags", {})
        kind = stop_kind(tags)
        if kind is None:
            continue
        points = ([(element["lat"], element["lon"])] if element["type"] == "node"
                  else [point for line in lines_of(element) for point in line])
        if points and distance_m(centre, _middle(points)) <= radius_m:
            lat, lon = _middle(points)
            stops.append(Stop(lat=round(lat, 6), lon=round(lon, 6), kind=kind, name=tags.get("name", "")))
    return stops


def parse_scenery(elements: list[dict], centre: Point, radius_m: float) -> list[Scenery]:
    """Collect the water, greenery, railways and districts to draw in the background."""
    scenery, coastlines = [], []
    for element in elements:
        tags = element.get("tags", {})
        if element["type"] == "node":
            continue
        if tags.get("natural") == "coastline":
            coastlines += lines_of(element)
            continue
        kind = scenery_kind(tags)
        if kind in AREA_SCENERY.values() and categorise(tags) is None:
            scenery += [Scenery(kind, polygon) for polygon in polygons_of(element)]
        elif kind in LINE_SCENERY.values():
            scenery += [Scenery(kind, [part]) for line in lines_of(element)
                        for part in clip_line_to_circle(line, centre, radius_m)]
    return scenery + [Scenery("water", sea) for sea in sea_shapes(coastlines, centre, radius_m)]
