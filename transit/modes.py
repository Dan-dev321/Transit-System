"""The kinds of transport a network can use.

To add trams, a tube or an overground:
  1. describe it here and add it to MODES
  2. if it doesn't run on roads, write a class with the same methods as RoadPaths in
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
    top_speed_kph: float
    share_of_limit: float       # average speed between stops, as a share of the speed limit
    capacity: int               # passengers in one vehicle
    seconds_at_stop: float      # slowing down, opening the doors and pulling away
    shortest_break_min: float   # rest at the end of the line before setting off again
    cost_per_hour: float        # mostly the driver, in euros
    cost_per_km: float          # fuel, tyres and repairs
    cost_per_day: float         # owning and storing one vehicle


BUS = Mode(
    id="bus", label="Bus", vehicle="bus", vehicles="buses", runs_on="roads",
    top_speed_kph=80, share_of_limit=0.7, capacity=75, seconds_at_stop=30, shortest_break_min=5,
    cost_per_hour=45, cost_per_km=1.2, cost_per_day=120,
)

MODES = {mode.id: mode for mode in [BUS]}
