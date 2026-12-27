"""Combine individual homes into neighbourhoods.

A town has thousands of houses, but nobody plans a bus route house by house. Homes
that share a street and stand close together become one neighbourhood, with one
outline and a count of the homes in it.
"""
from collections import defaultdict

import numpy as np
import shapely

from transit.geometry import Point, to_metres
from transit.land_use import HOME
from transit.location import Neighbourhood, Place, Road

JOIN_M = 24         # homes less than twice this far apart are joined together
TRIM_M = 14         # then the outline is pulled back in, to sit close to the homes
SIMPLIFY_M = 3      # drop outline corners that make less difference than this
SMALL_GROUP = 6     # groups with fewer homes than this join the nearest group...
NEARBY_M = 150      # ...if there is one this close


def group_homes(places: list[Place], roads: list[Road], centre: Point) -> tuple[list[Neighbourhood], list[Place]]:
    """Split the places into neighbourhoods and everything that isn't a home."""
    homes = [place for place in places if place.category == HOME]
    others = [place for place in places if place.category != HOME]
    if not homes:
        return [], others

    middles = shapely.points([to_metres((home.lat, home.lon), centre) for home in homes])
    streets = _nearest_street(middles, roads, centre)
    footprints = np.array([
        shapely.Polygon([to_metres(point, centre) for point in home.outline]) if home.outline else middle
        for home, middle in zip(homes, middles)
    ])

    # Homes on one street can still be far apart, so each street is split wherever
    # there is a gap. Growing every home makes close ones overlap and merge.
    grown = shapely.buffer(footprints, JOIN_M)
    groups = []                     # each is a list of positions in `homes`
    for members in _positions_by_value(streets):
        blocks = shapely.get_parts(shapely.union_all(grown[members]))
        block_of_home = shapely.STRtree(blocks).nearest(middles[members])
        groups += [members[chosen] for chosen in _positions_by_value(block_of_home)]
    groups = _merge_small_groups(groups, middles)

    shapes = _without_overlaps([shapely.buffer(shapely.union_all(grown[group]), -TRIM_M) for group in groups])
    neighbourhoods = [_describe([homes[i] for i in group], streets[group], shape, centre)
                      for group, shape in zip(groups, shapes)]
    return neighbourhoods, others


def _nearest_street(middles: np.ndarray, roads: list[Road], centre: Point) -> np.ndarray:
    """The name of the closest named street to each home."""
    named = [road for road in roads if road.name]
    if not named:
        return np.full(len(middles), "")
    lines = [shapely.LineString([to_metres(point, centre) for point in road.points]) for road in named]
    names = np.array([road.name for road in named])
    return names[shapely.STRtree(lines).nearest(middles)]


def _positions_by_value(values: np.ndarray) -> list[np.ndarray]:
    """Group positions by value: ["a", "b", "a"] gives [0, 2] and [1]."""
    positions = defaultdict(list)
    for position, value in enumerate(values):
        positions[value].append(position)
    return [np.array(group) for group in positions.values()]


def _merge_small_groups(groups: list[np.ndarray], middles: np.ndarray) -> list[np.ndarray]:
    """Add the odd few homes left on their own to the nearest proper group."""
    large = [group for group in groups if len(group) >= SMALL_GROUP]
    small = [group for group in groups if len(group) < SMALL_GROUP]
    if not large:
        return groups

    members = np.concatenate(large)
    owner = np.repeat(np.arange(len(large)), [len(group) for group in large])
    tree = shapely.STRtree(middles[members])
    additions, alone = defaultdict(list), []
    for group in small:
        nearest = tree.nearest(middles[group[0]])
        if shapely.distance(middles[members[nearest]], middles[group[0]]) <= NEARBY_M:
            additions[owner[nearest]].append(group)
        else:
            alone.append(group)
    return [np.concatenate([group, *additions[i]]) for i, group in enumerate(large)] + alone


def _without_overlaps(shapes: list) -> list:
    """Where two shapes overlap, leave the shared ground to the earlier one."""
    tree = shapely.STRtree(shapes)
    result = []
    for i, shape in enumerate(shapes):
        earlier = [shapes[j] for j in tree.query(shape) if j < i]
        remaining = shapely.difference(shape, shapely.union_all(earlier)) if earlier else shape
        result.append(remaining if remaining.area > 0 else shape)
    return result


def _describe(homes: list[Place], streets: np.ndarray, shape, centre: Point) -> Neighbourhood:
    names, counts = np.unique(streets, return_counts=True)
    shape = shapely.simplify(shape, SIMPLIFY_M)
    return Neighbourhood(
        name=str(names[counts.argmax()]),
        lat=round(sum(home.lat for home in homes) / len(homes), 6),
        lon=round(sum(home.lon for home in homes) / len(homes), 6),
        homes=len(homes),
        floor_area_m2=round(sum((home.area_m2 or 0) * (home.levels or 1) for home in homes)),
        shapes=[_to_degrees(part.exterior.coords, centre) for part in shapely.get_parts(shape)
                if part.geom_type == "Polygon" and part.area > 50],
        home_outlines=[home.outline for home in homes if home.outline],
    )


def _to_degrees(corners, centre: Point) -> list[Point]:
    """The reverse of to_metres."""
    _, metres_per_lat = to_metres((centre[0] + 1, centre[1]), centre)
    metres_per_lon, _ = to_metres((centre[0], centre[1] + 1), centre)
    return [(round(centre[0] + north / metres_per_lat, 6), round(centre[1] + east / metres_per_lon, 6))
            for east, north in corners]
