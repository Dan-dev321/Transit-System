"""Work out the shape of an OpenStreetMap element.

A way is one line of points. A relation is more awkward: the edge of a large lake may
be split into dozens of ways, in any order and direction, which must be joined up.
"""
from transit.geometry import Point, is_inside_polygon


def lines_of(element: dict, inner: bool = False) -> list[list[Point]]:
    """The lines that make up a way or relation, joined end to end where possible.

    With inner=True, return the holes in a relation instead of its outer edge.
    """
    if element["type"] == "way":
        raw_lines = [] if inner else [element.get("geometry", [])]
    else:
        raw_lines = [member.get("geometry", []) for member in element.get("members", [])
                     if member["type"] == "way" and (member.get("role") == "inner") == inner]
    # OpenStreetMap leaves gaps (None) where part of a shape is missing.
    lines = [[(p["lat"], p["lon"]) for p in line if p] for line in raw_lines]
    return join_lines([line for line in lines if len(line) > 1])


def join_lines(lines: list[list[Point]], keep_direction: bool = False) -> list[list[Point]]:
    """Join lines that share an end point, until each is closed or nothing fits.

    With keep_direction=True a line is never turned round to make it fit.
    """
    waiting = [list(line) for line in lines]
    joined = []
    while waiting:
        line = waiting.pop()
        while not is_closed(line):
            for other in waiting:
                if other[0] == line[-1]:
                    line = line + other[1:]
                elif other[-1] == line[0]:
                    line = other + line[1:]
                elif not keep_direction and other[-1] == line[-1]:
                    line = line + other[-2::-1]
                elif not keep_direction and other[0] == line[0]:
                    line = other[:0:-1] + line
                else:
                    continue
                waiting.remove(other)
                break
            else:           # nothing fitted
                break
        joined.append(line)
    return joined


def is_closed(line: list[Point]) -> bool:
    """A closed line ends where it began, so it has an inside."""
    return len(line) > 3 and line[0] == line[-1]


def polygons_of(element: dict) -> list[list[list[Point]]]:
    """Every separate area in an element, each as [outer edge, hole, hole, ...]."""
    holes = [line for line in lines_of(element, inner=True) if is_closed(line)]
    return [
        [outer] + [hole for hole in holes if is_inside_polygon(hole[0], outer)]
        for outer in lines_of(element) if is_closed(outer)
    ]
