"""The vehicles in a network's garage. Each route uses one type.

A Mode (modes.py) is a kind of transport, such as a bus. A VehicleType is one model of it,
such as a bus with 20 seats.
"""
from dataclasses import dataclass

from transit.modes import MODES
from transit.settings import is_number


@dataclass
class VehicleType:
    id: str
    name: str
    seats: int
    standing: int                   # people who can stand once the seats are full
    litres_per_100km: float
    repairs_per_km: float           # and tyres, in euros
    cost_per_day: float             # owning and storing one
    top_speed_kph: float = 80
    seconds_at_stop: float = 30     # slowing down, opening the doors and pulling away
    mode: str = "bus"

    @property
    def capacity(self) -> int:
        return self.seats + self.standing


# What each number may be, for checking what the page sends.
LIMITS = {
    "seats": (1, 1500), "standing": (0, 1500), "litres_per_100km": (0, 500), "repairs_per_km": (0, 100),
    "cost_per_day": (0, 100_000), "top_speed_kph": (5, 400), "seconds_at_stop": (0, 600),
}


def usual_garage() -> list[VehicleType]:
    """What a new network starts with."""
    return [
        VehicleType("large", "55-seat bus", 55, 20, 35, 0.60, 120),
        VehicleType("small", "20-seat bus", 20, 5, 15, 0.30, 60),
        VehicleType("double", "Double-decker", 75, 15, 42, 0.75, 170),
    ]


def find_mistake(garage: list[VehicleType]) -> str | None:
    """A reason this garage can't be used, or None if it is fine."""
    if not garage or len({vehicle.id for vehicle in garage}) != len(garage):
        return "The garage needs at least one vehicle, each with its own id."
    for vehicle in garage:
        if not isinstance(vehicle.name, str) or not vehicle.name.strip():
            return "Every vehicle needs a name."
        if vehicle.mode not in MODES:
            return f"{vehicle.name} is an unknown kind of transport."
        for name, (least, most) in LIMITS.items():
            value = getattr(vehicle, name)
            if not is_number(value) or not least <= value <= most:
                return f"{vehicle.name}: {name.replace('_', ' ')} must be from {least} to {most}."
    return None
