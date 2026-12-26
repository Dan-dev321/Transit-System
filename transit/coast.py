"""Work out where the sea is.

OpenStreetMap has no shape for the sea, only lines for the coast. They always run with
land on the left and water on the right, and that is enough to rebuild the sea.
"""
import math

from transit.geometry import Point, clip_line_to_circle, is_inside_polygon, to_metres
from transit.osm_shapes import is_closed, join_lines

CIRCLE_STEP = math.radians(2)


def sea_shapes(coastlines: list[list[Point]], centre: Point, radius_m: float) -> list[list[list[Point]]]:
    """Return each area of sea inside the circle, as [outer edge, island, island, ...].

    Imagine following a coast with the sea on your right. When you reach the edge of the
    circle, turn right and follow the edge until you meet the next coast. Carry on until
    you are back where you started, and you have walked all the way round one area of sea.
    """
    islands, coasts = [], []
    for line in join_lines(coastlines, keep_direction=True):
        parts = clip_line_to_circle(line, centre, radius_m)
        if is_closed(line) and len(parts) > 1 and parts[0][0] == line[0] and parts[-1][-1] == line[-1]:
            parts[0] = parts.pop() + parts[0][1:]       # it began and ended inside the circle
        for part in parts:
            (islands if is_closed(part) else coasts).append(part)

    # A coast that stops in the middle of the circle is unfinished, so it can't be used.
    coasts = [c for c in coasts if _on_edge(c[0], centre, radius_m) and _on_edge(c[-1], centre, radius_m)]
    if not coasts:
        if not islands:
            return []
        whole_circle = _along_edge(0, 2 * math.pi, centre, radius_m)
        return [[whole_circle + whole_circle[:1]] + islands]

    seas = []
    waiting = list(coasts)
    while waiting:
        coast = first = waiting.pop()
        edge = list(coast)
        while True:
            leaving = _direction(coast[-1], centre)
            next_coast = min(waiting + [first],
                             key=lambda c: _clockwise(leaving, _direction(c[0], centre)))
            turn = _clockwise(leaving, _direction(next_coast[0], centre))
            edge += _along_edge(leaving, turn, centre, radius_m)
            if next_coast is first:
                break
            waiting.remove(next_coast)
            edge += next_coast
            coast = next_coast
        seas.append([edge + edge[:1]])

    for island in islands:
        for sea in seas:
            if is_inside_polygon(island[0], sea[0]):
                sea.append(island)
    return seas


def _direction(point: Point, centre: Point) -> float:
    """The angle from the centre to a point, measured anticlockwise from east."""
    east, north = to_metres(point, centre)
    return math.atan2(north, east)


def _clockwise(start: float, end: float) -> float:
    """How far to turn clockwise to get from one angle to another."""
    return (start - end) % (2 * math.pi)


def _on_edge(point: Point, centre: Point, radius_m: float) -> bool:
    return abs(math.hypot(*to_metres(point, centre)) - radius_m) < 1


def _along_edge(start: float, turn: float, centre: Point, radius_m: float) -> list[Point]:
    """Points along the circle, going clockwise from an angle."""
    lat_per_m = 1 / to_metres((centre[0] + 1, centre[1]), centre)[1]
    lon_per_m = 1 / to_metres((centre[0], centre[1] + 1), centre)[0]
    steps = int(turn / CIRCLE_STEP)
    angles = [start - step * CIRCLE_STEP for step in range(1, steps + 1)]
    return [(centre[0] + radius_m * math.sin(a) * lat_per_m,
             centre[1] + radius_m * math.cos(a) * lon_per_m) for a in angles]
