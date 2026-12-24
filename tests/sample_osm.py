"""A tiny made-up town in the format Overpass uses, so tests need no internet.

        (4) side street
         |
  (1)---(2)---(3)   main street, one way from 1 to 3
"""
CENTRE = (52.65, -7.25)
RADIUS_M = 1000

NODES = {1: (52.65, -7.252), 2: (52.65, -7.25), 3: (52.65, -7.248), 4: (52.652, -7.25)}


def way(node_ids, **tags):
    tags = {key.replace("__", ":"): value for key, value in tags.items()}
    geometry = [{"lat": NODES[n][0], "lon": NODES[n][1]} for n in node_ids]
    return {"type": "way", "id": 1, "nodes": node_ids, "geometry": geometry, "tags": tags}


def outline(lat, lon, size=0.0002):
    """A square, listed the way OpenStreetMap does: the first corner is repeated."""
    corners = [(0, 0), (0, size), (size, size), (size, 0), (0, 0)]
    return [{"lat": lat + a, "lon": lon + b} for a, b in corners]


MAIN_STREET = way([1, 2, 3], highway="primary", oneway="yes", name="Main Street", maxspeed="30 mph")
SIDE_STREET = way([2, 4], highway="residential")
FOOTPATH = way([1, 4], highway="footway")

HOUSE = {"type": "way", "id": 2, "nodes": [9, 10, 11, 12, 9], "geometry": outline(52.651, -7.251),
         "tags": {"building": "house", "building:levels": "2"}}
SCHOOL = {"type": "relation", "id": 3, "tags": {"building": "yes", "amenity": "school", "name": "St Test's"},
          "members": [{"type": "way", "role": "outer", "geometry": outline(52.6505, -7.2505)},
                      {"type": "way", "role": "inner", "geometry": outline(52.6506, -7.2504, 0.00005)}]}
CAFE = {"type": "node", "id": 4, "lat": 52.6501, "lon": -7.2501, "tags": {"amenity": "cafe"}}
SHED = {"type": "node", "id": 5, "lat": 52.6501, "lon": -7.2501, "tags": {"building": "shed"}}
FAR_SHOP = {"type": "node", "id": 6, "lat": 52.70, "lon": -7.25, "tags": {"shop": "books"}}

ELEMENTS = [MAIN_STREET, SIDE_STREET, FOOTPATH, HOUSE, SCHOOL, CAFE, SHED, FAR_SHOP]
