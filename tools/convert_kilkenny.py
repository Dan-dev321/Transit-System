"""Convert the original project's Kilkenny files into the new format.

    python tools/convert_kilkenny.py kilkenny_roads.graphml kilkenny_pois.geojson

This was needed once and its result is already in data/locations/kilkenny.json.
It is kept so you can see where that file came from.
"""
import ast
import json
import sys
from pathlib import Path

import networkx as nx

sys.path.insert(0, str(Path(__file__).parent.parent))   # so `transit` can be found
from transit.geometry import distance_m, path_length_m
from transit.land_use import categorise
from transit.location import Location, Place, Road
from transit.storage import save_location


def first(value):
    """Merged roads store lists as text, "['30', '50']". Take the first entry."""
    return ast.literal_eval(value)[0] if value.startswith("[") else value


def read_roads(path: str) -> list[Road]:
    graph = nx.read_graphml(path)
    position = {n: (float(d["y"]), float(d["x"])) for n, d in graph.nodes(data=True)}
    roads, seen = [], set()
    for start, end, data in graph.edges(data=True):
        one_way = data["oneway"] == "True"
        if not one_way:
            # The file lists two-way roads once in each direction. Keep one.
            same_road = (frozenset((start, end)), round(float(data["length"])))
            if same_road in seen:
                continue
            seen.add(same_road)
        points = [position[start], position[end]]
        if "geometry" in data:      # "LINESTRING (lon lat, lon lat, ...)"
            pairs = data["geometry"].partition("(")[2].rstrip(")").split(",")
            points = [(float(lat), float(lon)) for lon, lat in (p.split() for p in pairs)]
        roads.append(Road(
            start=int(start), end=int(end), points=points,
            length_m=round(path_length_m(points), 1), kind=first(data["highway"]),
            speed_kph=round(float(data["speed_kph"]), 1), one_way=one_way,
            name=first(data.get("name", "")),
        ))
    return roads


def read_places(path: str) -> list[Place]:
    places = []
    for feature in json.loads(Path(path).read_text(encoding="utf-8"))["features"]:
        tags = {k: v for k, v in feature["properties"].items() if v}
        found = categorise(tags)
        if found:
            lon, lat = feature["geometry"]["coordinates"]
            places.append(Place(lat=round(lat, 6), lon=round(lon, 6), category=found[0],
                                tag=found[1], is_building="building" in tags,
                                name=tags.get("name", "")))
    return places


if __name__ == "__main__":
    roads, places = read_roads(sys.argv[1]), read_places(sys.argv[2])
    points = [p for road in roads for p in road.points] + [(p.lat, p.lon) for p in places]
    lats, lons = zip(*points)
    centre = ((min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2)
    radius_m = max(distance_m(centre, point) for point in points)
    location = Location(name="Kilkenny", lat=round(centre[0], 6), lon=round(centre[1], 6),
                        radius_m=round(radius_m + 50, -2), source="OpenStreetMap (original project files)",
                        saved_on="2026-12-24", roads=roads, places=places)
    print(f"Saved {save_location(location)}: {len(roads)} roads, {len(places)} places, radius {location.radius_m} m")
