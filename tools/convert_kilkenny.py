"""Convert the original project's Kilkenny files into the new format.

    python tools/convert_kilkenny.py kilkenny_roads.graphml kilkenny_pois.geojson

This was needed once and its result is already in data/locations/kilkenny.json.
It is kept so you can see where that file came from.
"""
import ast
import json
import sys
from dataclasses import replace
from pathlib import Path

import networkx as nx

sys.path.insert(0, str(Path(__file__).parent.parent))   # so `transit` can be found
from transit.geometry import clip_line_to_circle, distance_m, path_length_m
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


def cut_to_circle(roads: list[Road], centre, radius_m: float) -> list[Road]:
    cut_roads, new_id = [], -1
    for road in roads:
        for part in clip_line_to_circle(road.points, centre, radius_m):
            start, end = road.start, road.end
            if part[0] != road.points[0]:
                start, new_id = new_id, new_id - 1
            if part[-1] != road.points[-1]:
                end, new_id = new_id, new_id - 1
            cut_roads.append(replace(road, start=start, end=end, points=part,
                                     length_m=round(path_length_m(part), 1)))
    return cut_roads


if __name__ == "__main__":
    centre, radius_m = (52.654128, -7.244922), 3000      # holds 99% of the places
    roads = cut_to_circle(read_roads(sys.argv[1]), centre, radius_m)
    places = [p for p in read_places(sys.argv[2]) if distance_m(centre, (p.lat, p.lon)) <= radius_m]
    location = Location(name="Kilkenny", lat=centre[0], lon=centre[1], radius_m=radius_m,
                        source="OpenStreetMap (original project files)", saved_on="2026-12-24",
                        roads=roads, places=places)
    print(f"Saved {save_location(location)}: {len(roads)} roads, {len(places)} places")
