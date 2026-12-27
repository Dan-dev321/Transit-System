"""The kinds of transport a network can use.

To add another, such as a ferry:
  1. describe it here and add it to MODES
  2. describe at least one model of it in vehicles.py
  3. if it doesn't run on roads or tracks, write a class with the same methods as RoadPaths
     in road_paths.py, and add it to PATHFINDERS in lines.py

Stops, routes and timetables don't need to change: any mode can call at any stop.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Mode:
    id: str
    label: str
    vehicle: str                # what one is called, such as "bus"
    vehicles: str
    runs_on: str                # "roads" or "tracks", see lines.py
    share_of_limit: float       # usual speed between stops, as a share of the speed limit
    in_traffic: bool            # whether traffic slows it down
    tracks: tuple[str, ...] = ()    # the kinds of track it can use, see tracks.py
    tracks_note: str = ""       # how to explain that to somebody


BUS = Mode(id="bus", label="Bus", vehicle="bus", vehicles="buses", runs_on="roads", share_of_limit=0.7, in_traffic=True)

# These can share tracks, as long as each is a kind that all of them can use.
TRAM = Mode(id="tram", label="Tram", vehicle="tram", vehicles="trams", runs_on="tracks", share_of_limit=0.8, in_traffic=False,
            tracks=("street",), tracks_note="Trams can only run along streets.")
OVERGROUND = Mode(id="overground", label="Overground", vehicle="train", vehicles="trains", runs_on="tracks", share_of_limit=0.9, in_traffic=False,
                  tracks=("street", "open"), tracks_note="Overground trains can't use tunnels.")
UNDERGROUND = Mode(id="underground", label="Underground", vehicle="train", vehicles="trains", runs_on="tracks", share_of_limit=0.9, in_traffic=False,
                   tracks=("street", "open", "tunnel"))

MODES = {mode.id: mode for mode in [BUS, TRAM, OVERGROUND, UNDERGROUND]}
