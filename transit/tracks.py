"""Tracks for trams and trains: their curves, what is in their way, and the way along them.

A track joins two stations. There are three kinds:
  street   follows the roads between them. Trams can only use this kind
  open     goes anywhere above ground that isn't built on
  tunnel   goes under anything

One with a building in its way is "blocked": nothing can use it until it is moved, or made a
tunnel. Which kinds of track each kind of transport can use is in modes.py.
"""
import copy
import heapq
import math
from collections import defaultdict
from dataclasses import replace

from shapely import STRtree
from shapely.geometry import LineString, Polygon

from transit.geometry import METRES_PER_DEGREE, Point, distance_m, path_length_m, to_metres
from transit.land_use import TRANSPORT
from transit.location import Location
from transit.modes import Mode
from transit.network import OPEN, STREET, TUNNEL, Network, Track
from transit.road_paths import Pace, Path, Piece, RoadPaths

STEPS = 12                  # straight pieces drawn between one point of a curve and the next
HALF_WIDTH_M = 1.5          # of a train, when looking for buildings in the way
STREET_HALF_WIDTH_M = 0.5   # the same, along a street. Maps aren't exact, and streets can be narrow
FURTHEST_FROM_STREET_M = 30     # a station can be this far from the street that a track follows
STREET_KPH = 50             # the speed limit for trams and trains among other traffic
ACCELERATION = 1.0          # metres per second, gained or lost each second


class NoWay(ValueError):
    """There is no track to follow. The message says between where."""


# ---------------------------------------------------------------- the shape of a track

def curve(points: list[Point]) -> list[list[Point]]:
    """A smooth line through all the points, as a list of sections from each one to the next.

    This is a centripetal Catmull-Rom spline. Each section is a cubic whose direction at a point
    depends on the points either side, so the sections meet without a corner.
    """
    if len(points) < 3:
        return [[tuple(points[0]), tuple(points[-1])]]
    flat = [to_metres(point, points[0]) for point in points]
    # Imagine one more point beyond each end, so that the first and last sections have neighbours.
    flat = [_mirror(flat[1], flat[0]), *flat, _mirror(flat[-2], flat[-1])]
    squeeze = math.cos(math.radians(points[0][0]))
    sections = []
    for start, end, p0, p1, p2, p3 in zip(points, points[1:], flat, flat[1:], flat[2:], flat[3:]):
        inside = [_between(p0, p1, p2, p3, step / STEPS) for step in range(1, STEPS)]
        sections.append([tuple(start), *((points[0][0] + north / METRES_PER_DEGREE, points[0][1] + east / METRES_PER_DEGREE / squeeze)
                                         for east, north in inside), tuple(end)])
    return sections


def along_streets(streets: RoadPaths, points: list[Point]) -> list[list[Point]]:
    """The way along the streets from each point to the next, as a list of sections."""
    pace, sections, arrived_by = Pace(STREET_KPH, 1), [], None
    here = streets.positions(points[0])
    for i, point in enumerate(points[1:], start=1):
        is_last = i == len(points) - 1
        path = streets.find(here, streets.positions(point, only_nearest=not is_last), pace, arrived_by)
        here, arrived_by = [streets.ends_at(path)], path.pieces[-1]
        sections.append([p for piece in path.pieces for p in streets.points(piece)])
    # Join on the stations, which may be beside the street.
    sections[0].insert(0, tuple(points[0]))
    sections[-1].append(tuple(points[-1]))
    return sections


def onto_streets(network: Network, streets: RoadPaths) -> Network:
    """Move the points of street tracks into the nearest street, so that is where the page shows them."""
    return replace(network, tracks=[
        replace(track, points=[tuple(round(number, 6) for number in streets.nearest(tuple(point))) for point in track.points])
        if track.kind == STREET else track for track in network.tracks])


def middle_of(line: list[Point]) -> Point:
    """The point halfway along a line."""
    left = path_length_m(line) / 2
    for a, b in zip(line, line[1:]):
        length = distance_m(a, b)
        if length >= left and length > 0:
            return a[0] + left / length * (b[0] - a[0]), a[1] + left / length * (b[1] - a[1])
        left -= length
    return line[0]


def _mirror(point, centre):
    return 2 * centre[0] - point[0], 2 * centre[1] - point[1]


def _between(p0, p1, p2, p3, share: float):
    """The point `share` of the way from p1 to p2, by mixing the points in pairs, then the mixtures."""
    def after(t: float, a, b) -> float:
        return t + max(math.dist(a, b), 1e-6) ** 0.5        # the square root is what "centripetal" means

    def mix(a, b, start: float, end: float):
        part = (t - start) / (end - start)
        return a[0] + part * (b[0] - a[0]), a[1] + part * (b[1] - a[1])

    t0 = 0.0
    t1 = after(t0, p0, p1)
    t2 = after(t1, p1, p2)
    t3 = after(t2, p2, p3)
    t = t1 + share * (t2 - t1)
    a, b, c = mix(p0, p1, t0, t1), mix(p1, p2, t1, t2), mix(p2, p3, t2, t3)
    return mix(mix(a, b, t0, t2), mix(b, c, t1, t3), t1, t2)


# ---------------------------------------------------------------- buildings in the way

class Buildings:
    """The outline of every building in a location, arranged so that nearby ones are quick to find."""

    def __init__(self, location: Location):
        self.centre = (location.lat, location.lon)
        # Tracks may go into a station building.
        outlines = [place.outline for place in location.places if place.is_building and place.outline and place.category != TRANSPORT]
        outlines += [outline for group in location.neighbourhoods for outline in group.home_outlines]
        self.outlines = [outline for outline in outlines if len(outline) >= 3]
        self._shapes = [Polygon([to_metres(point, self.centre) for point in outline]).buffer(0) for outline in self.outlines]
        self._tree = STRtree(self._shapes)

    def in_the_way(self, line: list[Point], half_width: float = HALF_WIDTH_M) -> list[list[Point]]:
        """The outlines of the buildings that a track would go through."""
        track = LineString([to_metres(point, self.centre) for point in line]).buffer(half_width, cap_style="flat")
        return [self.outlines[i] for i in sorted(self._tree.query(track, predicate="intersects"))]


# ---------------------------------------------------------------- finding the way

class TrackPaths:
    """Paths for anything that runs on tracks. It has the same methods as RoadPaths."""

    def __init__(self, network: Network, buildings: Buildings, streets: RoadPaths):
        self.stations = {stop.id: stop for stop in network.stops if stop.station}
        self._at = {stop.point: stop.id for stop in network.stops}
        self._names = {stop.id: stop.name for stop in network.stops}
        self.tracks: list[Track] = network.tracks
        self.lines, self.middles, self.metres, self.blocked_by, self.problems = [], [], [], [], []
        for track in self.tracks:
            points = [self.stations[track.start].point, *(tuple(point) for point in track.points), self.stations[track.end].point]
            sections = along_streets(streets, points) if track.kind == STREET else curve(points)
            line = [point for section in sections for point in section]
            self.lines.append([point for i, point in enumerate(line) if i == 0 or point != line[i - 1]] if len(set(line)) > 1 else line[:2])
            self.middles.append([middle_of(section) for section in sections])
            self.metres.append(path_length_m(line))
            self._look_for_problems(track, points, line, buildings, streets)
        self.mode: Mode | None = None
        self._start_again()

    def _look_for_problems(self, track: Track, points: list[Point], line: list[Point], buildings: Buildings, streets: RoadPaths) -> None:
        blocked_by, problem = [], ""
        if track.kind != TUNNEL:
            blocked_by = buildings.in_the_way(line, STREET_HALF_WIDTH_M if track.kind == STREET else HALF_WIDTH_M)
        if blocked_by:
            problem = f"{len(blocked_by)} building{'' if len(blocked_by) == 1 else 's'} in the way."
        if track.kind == STREET:
            for station in (track.start, track.end):
                point = self.stations[station].point
                if distance_m(point, streets.nearest(point)) > FURTHEST_FROM_STREET_M:
                    problem = f"{self._names[station]} is too far from a street."
        self.blocked_by.append(blocked_by)
        self.problems.append(problem)

    def for_mode(self, mode: Mode) -> "TrackPaths":
        """The same tracks, but only using those that one kind of transport can run on."""
        found = copy.copy(self)
        found.mode = mode
        found._start_again()
        return found

    def _start_again(self) -> None:
        self._leaving = defaultdict(list)       # station -> (track number, forwards, the station at the other end)
        self._found = {}
        for i, track in enumerate(self.tracks):
            if not self.problems[i] and (self.mode is None or track.kind in self.mode.tracks):
                self._leaving[track.start].append((i, True, track.end))
                self._leaving[track.end].append((i, False, track.start))

    def positions(self, point: Point, only_nearest: bool = False) -> list[str]:
        """A position on the tracks is just the id of a station."""
        return [self._at[tuple(point)]]

    def find(self, starts: list[str], ends: list[str], pace: Pace, arrived_by: Piece | None = None) -> Path:
        """The shortest way between two stations. Trains can change direction at any station."""
        key = starts[0], ends[0]
        if key not in self._found:
            self._found[key] = self._search(*key)
        pieces = self._found[key]
        metres = sum(self.metres[piece.road] for piece in pieces)
        # The usual speed over the whole way, when some of it is in streets with a speed limit.
        hours = sum(self.metres[piece.road] / 1000 / self._limit(piece, pace) for piece in pieces)
        speed = metres / 1000 / hours * pace.share_of_limit / 3.6 if metres else 1
        return Path(pieces, running_time(metres, speed), metres)

    def _limit(self, piece: Piece, pace: Pace) -> float:
        return min(pace.top_speed_kph, STREET_KPH) if self.tracks[piece.road].kind == STREET else pace.top_speed_kph

    def _search(self, start: str, end: str) -> tuple[Piece, ...]:
        """Dijkstra's algorithm, as in road_paths.py, but nothing here is one-way."""
        for station in (start, end):
            if station not in self.stations:
                raise NoWay(f"{self._names[station]} isn't a station, so nothing on tracks can stop there.")
        queue, came_from, distance = [(0.0, start)], {}, {start: 0.0}
        while queue:
            metres, here = heapq.heappop(queue)
            if here == end:
                break
            if metres > distance[here]:
                continue
            for i, forwards, other in self._leaving[here]:
                total = metres + self.metres[i]
                if total < distance.get(other, math.inf):
                    distance[other], came_from[other] = total, (here, Piece(i, 0, 1) if forwards else Piece(i, 1, 0))
                    heapq.heappush(queue, (total, other))
        if end not in came_from:
            only = f" {self.mode.tracks_note}" if self.mode and self.mode.tracks_note else ""
            raise NoWay(f"There is no track it can use between {self._names[start]} and {self._names[end]}.{only}")
        pieces = []
        while end != start:
            end, piece = came_from[end]
            pieces.append(piece)
        return tuple(reversed(pieces))

    def ends_at(self, path: Path) -> str:
        track, forwards = self.tracks[path.pieces[-1].road], path.pieces[-1].forwards
        return track.end if forwards else track.start

    def points(self, piece: Piece) -> list[Point]:
        """Tracks are always used from one end to the other, so a piece is the whole of one."""
        return self.lines[piece.road] if piece.forwards else self.lines[piece.road][::-1]

    def is_tunnel(self, piece: Piece) -> bool:
        return self.tracks[piece.road].kind == TUNNEL


def running_time(metres: float, speed: float) -> float:
    """Seconds from standing still at one station to standing still at the next.

    Speeding up to v and slowing down again covers v² / a metres. If the stations are closer
    than that, the train never reaches full speed.
    """
    if metres >= speed ** 2 / ACCELERATION:
        return metres / speed + speed / ACCELERATION
    return 2 * math.sqrt(metres / ACCELERATION)


# ---------------------------------------------------------------- what it costs to build

def building_cost(paths: TrackPaths, rules) -> dict:
    """The one-off price of the tracks and stations, in millions. Blocked tracks can't be built."""
    built = [i for i in range(len(paths.tracks)) if not paths.problems[i]]
    km = {kind: sum(paths.metres[i] for i in built if paths.tracks[i].kind == kind) / 1000 for kind in (STREET, OPEN, TUNNEL)}
    at_station = defaultdict(list)
    for i in built:
        for station in (paths.tracks[i].start, paths.tracks[i].end):
            at_station[station].append(paths.tracks[i].kind)
    # A station is only underground if every track that reaches it is.
    under = sum(1 for station in paths.stations if at_station[station] and set(at_station[station]) == {TUNNEL})
    ground = len(paths.stations) - under
    parts = {
        "street": km[STREET] * rules.street_track_price, "open": km[OPEN] * rules.track_price, "tunnel": km[TUNNEL] * rules.tunnel_price,
        "stations": ground * rules.station_price, "underground_stations": under * rules.underground_station_price,
    }
    return {"total": sum(parts.values()), "parts": parts, "km": km, "stations": ground, "underground_stations": under}
