"""Keeps the live worlds that are running, one for each network that is open.

They live in memory, because they change many times a second. Their day, time and totals are
also saved every hour of world time, so closing the app doesn't lose them.
"""
import threading
from collections import OrderedDict

from transit import storage
from transit.world import HOUR, World
from transit.world_report import describe_film, describe_stop, describe_vehicle, describe_world

MOST_RUNNING = 4


class Worlds:
    def __init__(self, folder):
        self.folder = folder
        self._running = OrderedDict()       # (location, network) -> (world, when its files last changed)
        self._lock = threading.Lock()       # so that two requests can't move one world at once

    def now(self, location_id: str, network_id: str, make_plan) -> dict:
        """The world as it is, without moving its clock."""
        with self._lock:
            world = self._up_to_date(location_id, network_id, make_plan)
            world.film = type(world.film)()
            return describe_world(world)

    def advance(self, location_id: str, network_id: str, make_plan, seconds: float, shapes_known: int, skip: bool) -> dict:
        """Move the clock on, and describe what happened. Skipping only describes the end."""
        with self._lock:
            world = self._up_to_date(location_id, network_id, make_plan)
            hour = world.clock // HOUR
            world.advance(world.clock + seconds)
            if world.clock // HOUR != hour:
                storage.save_world(location_id, network_id, world.to_save(), self.folder)
            answer = describe_world(world) if skip else describe_film(world, shapes_known)
            world.film = type(world.film)()
            return answer

    def look(self, location_id: str, network_id: str, stop: str | None, vehicle: int | None) -> dict:
        """Details about one stop or vehicle in a world that is already running."""
        with self._lock:
            world, _ = self._running.get((location_id, network_id), (None, None))
            if not world:
                return {}
            return describe_stop(world, stop) if stop is not None else describe_vehicle(world, vehicle)

    def forget(self, location_id: str, network_id: str | None = None) -> None:
        with self._lock:
            for key in list(self._running):
                if key[0] == location_id and network_id in (None, key[1]):
                    del self._running[key]

    def _up_to_date(self, location_id: str, network_id: str, make_plan) -> World:
        """Find or make a world, and give it the latest network if that has been edited."""
        key = location_id, network_id
        changed = storage.last_changed(location_id, network_id, self.folder)
        world, seen = self._running.get(key, (None, None))
        if not world:
            world = World(make_plan(location_id, network_id), saved=storage.load_world(location_id, network_id, self.folder))
        elif seen != changed:
            world.change_plan(make_plan(location_id, network_id))
        self._running[key] = world, changed
        self._running.move_to_end(key)
        while len(self._running) > MOST_RUNNING:
            (old_location, old_network), (old_world, _) = self._running.popitem(last=False)
            storage.save_world(old_location, old_network, old_world.to_save(), self.folder)
        return world
