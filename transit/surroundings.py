"""Use what is around a building to work out more about it.

Most buildings in the world are only tagged building=yes. But if one has five shops
inside, or stands in a school's grounds, we can make a good guess at its purpose.
"""
import math
from collections import Counter, defaultdict

from transit.geometry import Point, distance_m, is_inside_polygon
from transit.land_use import (
    AREA_CATEGORIES, EDUCATION, HEALTH, INDUSTRY, LANDMARKS, TRANSPORT, UNKNOWN,
)
from transit.location import Place, Scenery

SMALLEST_BUILDING_M2 = 30           # anything smaller and undescribed is probably a shed
SAME_LANDMARK_M = 500               # two landmarks this close with one name are the same


class PointIndex:
    """Finds the points inside a shape quickly.

    Checking every point against every shape would take billions of steps in a city.
    So the points are sorted into a grid of squares first, and only the squares that
    a shape touches are looked at.
    """
    SQUARE = 0.002                  # degrees, roughly 200 m

    def __init__(self, points: list[Point]):
        self.points = points
        self.squares = defaultdict(list)
        for i, (lat, lon) in enumerate(points):
            self.squares[self._square(lat), self._square(lon)].append(i)

    def _square(self, degrees: float) -> int:
        return math.floor(degrees / self.SQUARE)

    def inside(self, shapes: list[list[Point]]) -> list[int]:
        """Positions in the list of the points inside shapes[0] but not in its holes."""
        edge, *holes = shapes
        lats, lons = zip(*edge)
        rows = range(self._square(min(lats)), self._square(max(lats)) + 1)
        columns = range(self._square(min(lons)), self._square(max(lons)) + 1)
        if len(rows) * len(columns) < len(self.squares):
            nearby = [(row, column) for row in rows for column in columns]
        else:
            nearby = [(r, c) for r, c in self.squares if r in rows and c in columns]
        return [
            i for square in nearby for i in self.squares.get(square, ())
            if is_inside_polygon(self.points[i], edge)
            and not any(is_inside_polygon(self.points[i], hole) for hole in holes)
        ]


def fill_in_purposes(places: list[Place], scenery: list[Scenery]) -> list[Place]:
    """Give undescribed buildings a category where there is good evidence for one.

    The best evidence is tried first: what is inside the building, then whose grounds
    it stands in, then what the neighbourhood is. Returns the places to keep.
    """
    places = [p for p in places
              if p.category != UNKNOWN or p.name or (p.area_m2 or 0) >= SMALLEST_BUILDING_M2]
    index = PointIndex([(p.lat, p.lon) for p in places])

    def guess(place: Place, category: str) -> None:
        if place.is_building and place.category == UNKNOWN:
            place.category, place.guessed = category, True

    for building in places:
        if building.category == UNKNOWN and building.outline:
            contents = [places[i] for i in index.inside([building.outline]) if not places[i].is_building]
            # A supermarket says more about a building than the three cafes inside it.
            best = [p for p in contents if p.tag in LANDMARKS] or contents
            if best:
                guess(building, Counter(p.category for p in best).most_common(1)[0][0])

    for grounds in places:
        if grounds.outline and not grounds.is_building and \
                grounds.category in (EDUCATION, HEALTH, INDUSTRY, TRANSPORT):
            for i in index.inside([grounds.outline]):
                guess(places[i], grounds.category)

    # Smaller areas go first, because a row of shops may be inside a residential area.
    areas = [area for area in scenery if area.kind in AREA_CATEGORIES]
    for area in sorted(areas, key=lambda area: _size(area.shapes[0])):
        for i in index.inside(area.shapes):
            guess(places[i], AREA_CATEGORIES[area.kind])
    return places


def choose_landmarks(places: list[Place]) -> None:
    """Mark the best-known places, once each.

    A school is often mapped several times: its grounds, then each building. Only the
    largest one with each name becomes a landmark.
    """
    chosen = defaultdict(list)
    for place in sorted(places, key=lambda place: -(place.area_m2 or 0)):
        rank = LANDMARKS.get(place.tag)
        if not rank or not place.name:
            continue
        position = (place.lat, place.lon)
        if all(distance_m(position, other) > SAME_LANDMARK_M for other in chosen[place.name]):
            place.landmark = rank
            chosen[place.name].append(position)


def _size(edge: list[Point]) -> float:
    lats, lons = zip(*edge)
    return (max(lats) - min(lats)) * (max(lons) - min(lons))
