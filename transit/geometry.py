"""Small pieces of map maths: distances and areas on the Earth's surface."""
import math

EARTH_RADIUS_M = 6_371_009
METRES_PER_DEGREE = math.pi * EARTH_RADIUS_M / 180   # about 111,195 m

# A point is always a (latitude, longitude) pair in degrees.
Point = tuple[float, float]


def to_metres(point: Point, origin: Point) -> tuple[float, float]:
    """Return how far `point` is (east, north) of `origin`, in metres.

    One degree of latitude is the same length everywhere, but lines of longitude
    squeeze together towards the poles, so a degree of longitude shrinks by
    cos(latitude). This treats the Earth as flat, which is fine across a city.
    """
    # Wrapping keeps the answer right on either side of the 180 degree line.
    degrees_east = (point[1] - origin[1] + 180) % 360 - 180
    degrees_north = point[0] - origin[0]
    east = degrees_east * METRES_PER_DEGREE * math.cos(math.radians(origin[0]))
    north = degrees_north * METRES_PER_DEGREE
    return east, north


def distance_m(a: Point, b: Point) -> float:
    """Straight-line distance between two nearby points, in metres."""
    return math.hypot(*to_metres(b, origin=a))


def path_length_m(points: list[Point]) -> float:
    """Length of a line drawn through all the points in order."""
    return sum(distance_m(a, b) for a, b in zip(points, points[1:]))


def clip_line_to_circle(points: list[Point], centre: Point, radius_m: float) -> list[list[Point]]:
    """Return the parts of a line that lie inside a circle.

    There can be several parts, because a winding road may leave the circle and
    come back. Each part is cut exactly at the circle's edge.
    """
    parts: list[list[Point]] = []
    current: list[Point] = []
    for a, b in zip(points, points[1:]):
        inside = _part_inside_circle(to_metres(a, centre), to_metres(b, centre), radius_m)
        if inside is None:
            continue
        enters, leaves = inside
        if not current:
            current = [_between(a, b, enters)]
        current.append(_between(a, b, leaves))
        if leaves < 1:              # the road goes out of the circle here
            parts.append(current)
            current = []
    if current:
        parts.append(current)
    return parts


def _part_inside_circle(a, b, radius_m: float) -> tuple[float, float] | None:
    """Find where the straight line from a to b is inside a circle centred on (0, 0).

    A point on the line is a + t(b - a), where t runs from 0 to 1. It is on the
    circle when its distance from the centre equals the radius, and squaring that
    gives a quadratic in t. The answer is the range of t that is inside.
    """
    dx, dy = b[0] - a[0], b[1] - a[1]
    A = dx * dx + dy * dy
    B = 2 * (a[0] * dx + a[1] * dy)
    C = a[0] ** 2 + a[1] ** 2 - radius_m ** 2
    discriminant = B * B - 4 * A * C
    if A == 0 or discriminant <= 0:
        return None
    root = math.sqrt(discriminant)
    enters = max(0.0, (-B - root) / (2 * A))
    leaves = min(1.0, (-B + root) / (2 * A))
    return (enters, leaves) if enters < leaves else None


def _between(a: Point, b: Point, t: float) -> Point:
    """The point a fraction t of the way from a to b."""
    if t == 0:
        return a
    if t == 1:
        return b
    return a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])


def is_inside_polygon(point: Point, corners: list[Point]) -> bool:
    """Draw a line from the point to the edge of the world and count crossings.

    An odd number of crossings means the point started inside.
    """
    lat, lon = point
    inside = False
    for (lat1, lon1), (lat2, lon2) in zip(corners, corners[1:] + corners[:1]):
        if (lat1 > lat) != (lat2 > lat):
            crossing_lon = lon1 + (lat - lat1) / (lat2 - lat1) * (lon2 - lon1)
            if crossing_lon > lon:
                inside = not inside
    return inside


def polygon_area_m2(corners: list[Point]) -> float:
    """Area enclosed by the corners, using the shoelace formula."""
    flat = [to_metres(corner, origin=corners[0]) for corner in corners]
    twice_area = sum(
        x1 * y2 - x2 * y1
        for (x1, y1), (x2, y2) in zip(flat, flat[1:] + flat[:1])
    )
    return abs(twice_area) / 2
