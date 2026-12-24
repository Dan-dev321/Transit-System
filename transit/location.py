"""What the app knows about one location: its roads and its places."""
from dataclasses import dataclass, field

from transit.geometry import Point


@dataclass
class Road:
    """One stretch of road between two junctions.

    `start` and `end` are OpenStreetMap's id numbers for the junctions. Two roads
    that share a junction id are connected, which is how routes will be found.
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
    """Somewhere people live, work or visit."""
    lat: float
    lon: float
    category: str           # one of the categories in land_use.py
    tag: str                # the OpenStreetMap tag it came from, "building=house"
    is_building: bool
    name: str = ""
    area_m2: float | None = None    # ground covered, if the outline is known
    levels: float | None = None     # number of storeys, if recorded


@dataclass
class Location:
    """A circle on the map and everything inside it."""
    name: str
    lat: float
    lon: float
    radius_m: float
    source: str
    saved_on: str           # date, as YYYY-MM-DD
    roads: list[Road] = field(default_factory=list)
    places: list[Place] = field(default_factory=list)
