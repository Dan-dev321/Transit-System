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


def polygon_area_m2(corners: list[Point]) -> float:
    """Area enclosed by the corners, using the shoelace formula."""
    flat = [to_metres(corner, origin=corners[0]) for corner in corners]
    twice_area = sum(
        x1 * y2 - x2 * y1
        for (x1, y1), (x2, y2) in zip(flat, flat[1:] + flat[:1])
    )
    return abs(twice_area) / 2
