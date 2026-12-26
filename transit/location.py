"""What the app knows about one location."""
from dataclasses import dataclass, field

from transit.geometry import Point

# Raise this when the saved data gains something new, so that older files can be
# recognised and downloaded again. Files from before this existed count as 1.
FORMAT = 3


@dataclass
class Road:
    """One stretch of road between two junctions.

    `start` and `end` are OpenStreetMap's id numbers for the junctions. Two roads
    that share a junction id are connected, which is how routes will be found.
    Where a road was cut at the edge of the circle, that end has a negative id.
    If `one_way` is true, buses may only travel from `start` to `end`.
    """
    start: int
    end: int
    points: list[Point]
    length_m: float
    kind: str               # OpenStreetMap's road type, such as "residential"
    speed_kph: float
    one_way: bool
    name: str = ""


@dataclass
class Place:
    """Somewhere people work, learn, shop or visit."""
    lat: float
    lon: float
    category: str           # one of the categories in land_use.py
    tag: str                # the OpenStreetMap tag it came from, "building=house"
    is_building: bool
    name: str = ""
    area_m2: float | None = None    # ground covered, if the outline is known
    levels: float | None = None     # number of storeys, if recorded
    outline: list[Point] | None = None      # its shape on the ground, if known
    guessed: bool = False           # the category was worked out from its surroundings
    landmark: int | None = None     # 1 for the best-known places, 2 for the next, or None


@dataclass
class Neighbourhood:
    """A group of homes close together, usually on the same street."""
    name: str                       # the street most of the homes are on
    lat: float
    lon: float
    homes: int                      # number of buildings; a block of flats counts once
    floor_area_m2: float            # total over all storeys, 0 if no outlines are known
    shapes: list[list[Point]]       # drawn around the homes; usually one
    home_outlines: list[list[Point]] = field(default_factory=list)      # only for drawing


@dataclass
class Stop:
    """Somewhere public transport already stops."""
    lat: float
    lon: float
    kind: str               # "train", "tram" or "bus"
    name: str = ""


@dataclass
class Scenery:
    """Something drawn to make the map recognisable, such as a river or a railway.

    The kinds are listed in land_use.py. For areas, the first shape is the outer edge
    and any others are holes in it, such as islands. Lines have a single shape.
    """
    kind: str
    shapes: list[list[Point]]


@dataclass
class Location:
    """A circle on the map and everything inside it."""
    name: str
    lat: float
    lon: float
    radius_m: float
    source: str
    saved_on: str           # date, as YYYY-MM-DD
    format: int = 1
    roads: list[Road] = field(default_factory=list)
    neighbourhoods: list[Neighbourhood] = field(default_factory=list)
    places: list[Place] = field(default_factory=list)       # everything except homes
    stops: list[Stop] = field(default_factory=list)
    scenery: list[Scenery] = field(default_factory=list)
