"""Turn a network into plain lists and dictionaries that can be sent to the page."""
from collections import defaultdict
from dataclasses import asdict

from transit.lines import Line, Pathfinders, trace
from transit.modes import MODES
from transit.network import Network, real_stops
from transit.road_paths import Piece
from transit.settings import make_rules

SIDES = [0, 1, -1, 2, -2, 3, -3, 4, -4]     # the middle of the road first, then either side


def describe_network(network: Network, pathfinders: Pathfinders, rules=make_rules()) -> dict:
    traced = [trace(route, network, pathfinders, rules) for route in network.routes]
    used = [[piece for line in lines for piece in _roads_used(line, pathfinders)] for lines in traced]
    sides = _choose_sides([{road for road, *_ in pieces} for pieces in used])
    return {
        "network": asdict(network),
        "lines": [
            {
                "route": lines[0].route.id,
                "side": side,
                # Every type of vehicle goes the same way, or very nearly, so the first will do.
                "legs": [_describe_leg(leg, pathfinders[lines[0].mode.runs_on]) for leg in lines[0].out],
                "pieces": _pieces_to_draw(pieces, pathfinders[lines[0].mode.runs_on]),
                "metres_out": round(sum(leg.metres for leg in lines[0].out)),
                "metres_back": round(sum(leg.metres for leg in lines[0].back)),
                **_describe_timetables(lines),
            }
            for lines, pieces, side in zip(traced, used, sides)
        ],
        "real_stops": [asdict(stop) for stop in real_stops(pathfinders.location)],
        "modes": [asdict(mode) for mode in MODES.values()],
    }


def _describe_timetables(lines: list[Line]) -> dict:
    """The whole route's totals, then each type of vehicle, then each shift."""
    timetables = [line.timetable for line in lines]
    return {
        "vehicles": sum(timetable.vehicles for timetable in timetables),
        "departures": sum(timetable.departures for timetable in timetables),
        "km_per_day": sum(timetable.km_per_day for timetable in timetables),
        "kinds": [{
            "vehicle": line.vehicle.id, "minutes_out": line.timetable.minutes_out, "minutes_back": line.timetable.minutes_back,
            "round_trip_min": line.timetable.round_trip_min, "vehicles": line.timetable.vehicles,
        } for line in lines],
        "shifts": sorted(({
            "shift": spell.shift, "vehicle": line.vehicle.id, "start": spell.start, "end": spell.end, "every": spell.every,
            "vehicles": spell.vehicles, "first": spell.times[0],
        } for line in lines for spell in line.timetable.spells), key=lambda shift: shift["shift"]),
    }


def _describe_leg(leg, finder) -> dict:
    """The outward path between two stops, which can be dragged on the map."""
    return {"start": leg.start, "end": leg.end, "points": leg_points(leg, finder)}


def leg_points(leg, finder) -> list:
    return _rounded([point for path in leg.paths for piece in path.pieces for point in finder.points(piece)])


def _roads_used(line: Line, pathfinders: Pathfinders) -> list[tuple]:
    """Every piece of road the line uses, as (road, low, high, forwards)."""
    return [(piece.road, min(piece.start, piece.end), max(piece.start, piece.end), piece.forwards)
            for leg in line.out + line.back for path in leg.paths for piece in path.pieces
            if piece.start != piece.end]


def _pieces_to_draw(used: list[tuple], finder) -> list[dict]:
    """Each piece once, saying whether it is used in one direction or both.

    Pieces are always drawn from west to east. Then two routes on the same road, going
    opposite ways, still agree on which side is which and can be drawn next to each other.
    """
    directions = defaultdict(set)
    for road, low, high, forwards in used:
        directions[road, low, high].add(forwards)
    drawn = []
    for (road, low, high), ways in directions.items():
        points = finder.points(Piece(road, low, high))
        reversed_ = points[-1][1] < points[0][1]
        both = len(ways) == 2
        drawn.append({
            "points": _rounded(points[::-1] if reversed_ else points),
            "both_ways": both,
            "backwards": not both and (True in ways) == reversed_,
        })
    return drawn


def _choose_sides(roads: list[set]) -> list[int]:
    """Give each line a side of the road, so that lines sharing a road don't overlap."""
    sides = []
    for i, mine in enumerate(roads):
        taken = {sides[j] for j in range(i) if roads[j] & mine}
        sides.append(next((side for side in SIDES if side not in taken), 0))
    return sides


def _rounded(points: list) -> list:
    return [(round(lat, 6), round(lon, 6)) for lat, lon in points]
