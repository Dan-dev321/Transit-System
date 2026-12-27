"""Find the quickest way along the roads from one point to another.

The roads form a graph: junctions joined by roads, with one-way streets only usable in
one direction. The search is Dijkstra's algorithm. It always explores the closest
junction it hasn't finished with, so the first time it finishes with one, it has found
the quickest way there.
"""
import heapq
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from transit.geometry import Point, distance_m, to_metres
from transit.location import Location, Road

STOP_REACH_M = 30       # a stop can also be served from roads this much further away
TURN_ROUND_S = 120      # how strongly to avoid turning round in the road


@dataclass(frozen=True)
class Pace:
    """How fast a vehicle can go."""
    top_speed_kph: float
    share_of_limit: float       # its average speed, as a share of each road's speed limit


@dataclass(frozen=True)
class Position:
    """A place on a road, `along` metres from its start."""
    road: int
    along: float
    away_m: float = 0           # how far it is from the point that was asked for


@dataclass(frozen=True)
class Piece:
    """Part of a road, travelled from `start` to `end` metres along it.

    If start is greater than end, it is being driven backwards.
    """
    road: int
    start: float
    end: float

    @property
    def forwards(self) -> bool:
        return self.end >= self.start


@dataclass(frozen=True)
class Path:
    pieces: tuple[Piece, ...]
    seconds: float
    metres: float


class RoadPaths:
    """Paths for anything that drives on roads."""

    def __init__(self, location: Location):
        self.centre = (location.lat, location.lon)
        self.roads = _connected_roads(location.roads)
        self._leaving = defaultdict(list)           # junction -> roads that can be taken from it
        for i, road in enumerate(self.roads):
            self._leaving[road.start].append((i, True, road.end))
            if not road.one_way:
                self._leaving[road.end].append((i, False, road.start))
        self._prepare_nearest()
        self._found, self._positions = {}, {}       # paths and positions already worked out

    # ------------------------------------------------ positions

    def nearest(self, point: Point) -> Point:
        """The closest place to a point where a vehicle can go."""
        position = self.positions(point, only_nearest=True)[0]
        return self.point_at(position.road, position.along)

    def positions(self, point: Point, only_nearest: bool = False) -> list[Position]:
        """Where on the roads a point could be served from, closest first.

        A stop usually has more than one: the two sides of a dual carriageway, or two
        one-way streets next to each other, are different roads.
        """
        key = (*point, only_nearest)
        if key not in self._positions:
            self._positions[key] = self._find_positions(point, only_nearest)
        return self._positions[key]

    def _find_positions(self, point: Point, only_nearest: bool) -> list[Position]:
        # Find the closest place on every straight stretch of every road at once.
        p = np.array(to_metres(point, self.centre))
        t = np.clip(((p - self._from) * self._step).sum(axis=1) / self._step_squared, 0, 1)
        away = np.linalg.norm(self._from + t[:, None] * self._step - p, axis=1)
        limit = away.min() + (0 if only_nearest else STOP_REACH_M)
        best = {}
        for i in np.argsort(away):
            if away[i] > limit:
                break
            road = int(self._road_of[i])
            if road not in best:
                along = self._along[i] + t[i] * np.sqrt(self._step_squared[i])
                along = min(float(along), self.roads[road].length_m)
                best[road] = Position(road, round(along, 1), float(away[i]))
        return list(best.values())

    def _prepare_nearest(self) -> None:
        starts, steps, road_of, along = [], [], [], []
        for i, road in enumerate(self.roads):
            corners = [to_metres(point, self.centre) for point in road.points]
            travelled = 0.0
            for (x1, y1), (x2, y2), a, b in zip(corners, corners[1:], road.points, road.points[1:]):
                starts.append((x1, y1))
                steps.append((x2 - x1, y2 - y1))
                road_of.append(i)
                along.append(travelled)
                travelled += distance_m(a, b)
        self._from, self._step = np.array(starts), np.array(steps)
        self._step_squared = np.maximum((self._step ** 2).sum(axis=1), 1e-9)
        self._road_of, self._along = np.array(road_of), np.array(along)

    # ------------------------------------------------ searching

    def find(self, starts: list[Position], ends: list[Position], pace: Pace,
             arrived_by: Piece | None = None) -> Path:
        """The quickest path from any of the starts to any of the ends.

        `arrived_by` is how the vehicle got to the start. Setting off back the way it
        came would mean turning round in the road, so that is avoided where possible.
        """
        key = (tuple(starts), tuple(ends), pace, arrived_by and (arrived_by.road, arrived_by.forwards))
        if key not in self._found:
            self._found[key] = self._search(starts, ends, pace, arrived_by)
        return self._found[key]

    def _search(self, starts, ends, pace_of, arrived_by) -> Path:
        pace = [3.6 / (min(road.speed_kph, pace_of.top_speed_kph) * pace_of.share_of_limit) for road in self.roads]
        finishing = defaultdict(list)               # junction -> ways to finish from it
        best_cost, best_end = float("inf"), None
        queue, cost_to, came_from, count = [], {}, {}, 0

        def turn_cost(road: int, forwards: bool) -> float:
            turning = arrived_by and arrived_by.road == road and arrived_by.forwards != forwards
            return TURN_ROUND_S if turning else 0

        for end in ends:
            road = self.roads[end.road]
            finishing[road.start].append((Piece(end.road, 0, end.along), end.away_m))
            if not road.one_way:
                finishing[road.end].append((Piece(end.road, road.length_m, end.along), end.away_m))

        def reach(junction, cost, piece, previous):
            nonlocal count
            if cost < cost_to.get(junction, float("inf")):
                cost_to[junction] = cost
                came_from[junction] = (piece, previous)
                count += 1                          # so that equal costs never compare junctions
                heapq.heappush(queue, (cost, count, junction))

        for start in starts:
            road, seconds = self.roads[start.road], pace[start.road]
            # Being further from the stop costs a little, so the closest road is preferred.
            reach(road.end, start.away_m + (road.length_m - start.along) * seconds + turn_cost(start.road, True),
                  Piece(start.road, start.along, road.length_m), None)
            if not road.one_way:
                reach(road.start, start.away_m + start.along * seconds + turn_cost(start.road, False),
                      Piece(start.road, start.along, 0), None)
            for end in ends:                        # both on the same road
                forwards = end.along >= start.along
                if end.road == start.road and (forwards or not road.one_way):
                    cost = (start.away_m + end.away_m + abs(end.along - start.along) * seconds
                            + (turn_cost(start.road, forwards) if end.along != start.along else 0))
                    if cost < best_cost:
                        best_cost, best_end = cost, (Piece(start.road, start.along, end.along), None)

        while queue:
            cost, _, junction = heapq.heappop(queue)
            if cost >= best_cost:
                break
            if cost > cost_to[junction]:
                continue
            last = came_from[junction][0]

            def back_again(road: int, forwards: bool) -> float:
                return TURN_ROUND_S if last.road == road and last.forwards != forwards else 0

            for piece, away_m in finishing.get(junction, ()):
                total = cost + away_m + abs(piece.end - piece.start) * pace[piece.road] + back_again(piece.road, piece.forwards)
                if total < best_cost:
                    best_cost, best_end = total, (piece, junction)
            for road, forwards, other in self._leaving[junction]:
                length = self.roads[road].length_m
                piece = Piece(road, 0, length) if forwards else Piece(road, length, 0)
                reach(other, cost + length * pace[road] + back_again(road, forwards), piece, junction)

        # Follow the steps back from the end to the start.
        pieces, (piece, junction) = [], best_end
        while True:
            pieces.append(piece)
            if junction is None:
                break
            piece, junction = came_from[junction]
        pieces.reverse()
        moving = [p for p in pieces if p.start != p.end] or pieces[-1:]
        return Path(tuple(moving), sum(abs(p.end - p.start) * pace[p.road] for p in moving),
                    sum(abs(p.end - p.start) for p in moving))

    # ------------------------------------------------ turning paths into lines

    def ends_at(self, path: Path) -> Position:
        last = path.pieces[-1]
        return Position(last.road, last.end)

    def points(self, piece: Piece) -> list[Point]:
        """The line to draw for one piece."""
        road, low, high = self.roads[piece.road], min(piece.start, piece.end), max(piece.start, piece.end)
        line, travelled = [self.point_at(piece.road, low)], 0.0
        for a, b in zip(road.points, road.points[1:]):
            travelled += distance_m(a, b)
            if low < travelled < high:
                line.append(tuple(b))
        line.append(self.point_at(piece.road, high))
        return line if piece.forwards else line[::-1]

    def point_at(self, road: int, along: float) -> Point:
        points, travelled = self.roads[road].points, 0.0
        for a, b in zip(points, points[1:]):
            length = distance_m(a, b)
            if travelled + length >= along and length > 0:
                t = (along - travelled) / length
                return a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])
            travelled += length
        return tuple(points[-1])


def _connected_roads(roads: list[Road]) -> list[Road]:
    """Keep the largest set of roads where you can get from anywhere to anywhere else.

    This leaves out roads that were cut off at the edge of the circle, and one-way
    streets that lead out of it, where a bus would get stuck.
    """
    onwards, backwards = defaultdict(set), defaultdict(set)
    for road in roads:
        directions = [(road.start, road.end)] if road.one_way else [(road.start, road.end), (road.end, road.start)]
        for a, b in directions:
            onwards[a].add(b)
            backwards[b].add(a)

    remaining, best = {j for road in roads for j in (road.start, road.end)}, set()
    while len(remaining) > len(best):
        junction = next(iter(remaining))
        # Junctions we can reach that can also reach us.
        group = _reachable(junction, onwards) & _reachable(junction, backwards)
        best = max(best, group, key=len)
        remaining -= group
    return [road for road in roads if road.start in best and road.end in best]


def _reachable(start: int, neighbours: dict) -> set[int]:
    seen, waiting = {start}, [start]
    while waiting:
        for other in neighbours[waiting.pop()]:
            if other not in seen:
                seen.add(other)
                waiting.append(other)
    return seen
