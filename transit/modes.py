"""The kinds of transport a network can use.

To add trams, a tube or an overground:
  1. describe it here and add it to MODES
  2. describe at least one model of it in vehicles.py
  3. if it doesn't run on roads, write a class with the same methods as RoadPaths in
     road_paths.py, and add it to PATHFINDERS in lines.py

Stops, routes and timetables don't need to change: any mode can call at any stop.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Mode:
    id: str
    label: str
    vehicle: str                # what one is called, such as "bus"
    vehicles: str
    runs_on: str                # which pathfinder to use, see lines.py
    share_of_limit: float       # average speed between stops, as a share of the speed limit
    in_traffic: bool            # whether traffic slows it down


BUS = Mode(id="bus", label="Bus", vehicle="bus", vehicles="buses", runs_on="roads", share_of_limit=0.7, in_traffic=True)

MODES = {mode.id: mode for mode in [BUS]}
