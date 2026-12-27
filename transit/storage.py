"""Save locations as JSON files, so each one is only downloaded once."""
import json
import re
import shutil
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path

from transit.calendar import Calendar, read_calendar
from transit.coming_and_going import MOST_PERCENT, Settings
from transit.location import Location, Neighbourhood, Place, Road, Scenery, Stop
from transit.network import Detour, Network, NetworkStop, Route, Shift, Track
from transit.settings import BY_ID
from transit.vehicles import VehicleType, usual_garage

LOCATIONS_FOLDER = Path(__file__).parent.parent / "data" / "locations"


def save_location(location: Location, folder: Path = LOCATIONS_FOLDER) -> str:
    """Write the location to a new file and return its id (the file name)."""
    folder.mkdir(parents=True, exist_ok=True)
    location_id = _unused_id(location.name, folder)
    write_location(location_id, location, folder)
    return location_id


def write_location(location_id: str, location: Location, folder: Path = LOCATIONS_FOLDER) -> None:
    """Write the location to the file with this id, replacing what was there."""
    text = json.dumps(asdict(location), ensure_ascii=False, separators=(",", ":"))
    (folder / f"{location_id}.json").write_text(text, encoding="utf-8")


def load_location(location_id: str, folder: Path = LOCATIONS_FOLDER) -> Location:
    """Read a saved location. Raises KeyError if there isn't one with this id."""
    data = json.loads(location_file(location_id, folder).read_text(encoding="utf-8"))
    data["roads"] = [Road(**road) for road in data["roads"]]
    data["places"] = [Place(**place) for place in data["places"]]
    # Older files don't have these.
    data["neighbourhoods"] = [Neighbourhood(**group) for group in data.get("neighbourhoods", [])]
    data["stops"] = [Stop(**stop) for stop in data.get("stops", [])]
    data["scenery"] = [Scenery(**scenery) for scenery in data.get("scenery", [])]
    return Location(**data)


def delete_location(location_id: str, folder: Path = LOCATIONS_FOLDER) -> None:
    """Delete a saved location. Raises KeyError if there isn't one with this id."""
    location_file(location_id, folder).unlink()
    _settings_file(location_id, folder).unlink(missing_ok=True)
    _calendar_file(location_id, folder).unlink(missing_ok=True)
    shutil.rmtree(_networks_folder(location_id, folder), ignore_errors=True)
    shutil.rmtree(folder / "worlds" / location_id, ignore_errors=True)


def location_file(location_id: str, folder: Path = LOCATIONS_FOLDER) -> Path:
    """Where a location is saved. Raises KeyError if there isn't one with this id."""
    if location_id not in list_ids(folder):
        raise KeyError(location_id)
    return folder / f"{location_id}.json"


def list_summaries(folder: Path = LOCATIONS_FOLDER) -> list[dict]:
    """The id, name and radius of every saved location."""
    summaries = []
    for location_id in list_ids(folder):
        path = folder / f"{location_id}.json"
        name, radius_m = _read_summary(path, path.stat().st_mtime_ns)
        summaries.append({"id": location_id, "name": name, "radius_m": radius_m})
    return summaries


@lru_cache(maxsize=200)
def _read_summary(path: Path, last_changed: int) -> tuple[str, float]:
    """Remembered until the file changes, because reading a large one takes a while."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["name"], data["radius_m"]


def save_settings(location_id: str, settings: Settings, folder: Path = LOCATIONS_FOLDER) -> None:
    """Remember a location's travel settings.

    They have their own file, so downloading the location again doesn't lose them.
    """
    location_file(location_id, folder)      # checks that the location exists
    path = _settings_file(location_id, folder)
    path.parent.mkdir(exist_ok=True)
    # The percentages and the changed numbers share one flat file.
    data = asdict(settings)
    path.write_text(json.dumps({**data.pop("changed"), **data}), encoding="utf-8")


def load_settings(location_id: str, folder: Path = LOCATIONS_FOLDER) -> Settings:
    path = _settings_file(location_id, folder)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    flows = {name: data.pop(name, None) for name in MOST_PERCENT}
    # Settings that no longer exist, or that aren't set, are left out.
    changed = {name: value for name, value in data.items() if name in BY_ID and value is not None}
    return Settings(**flows, changed=changed)


def _settings_file(location_id: str, folder: Path) -> Path:
    return folder / "settings" / f"{location_id}.json"


def save_calendar(location_id: str, calendar: Calendar, folder: Path = LOCATIONS_FOLDER) -> None:
    location_file(location_id, folder)      # checks that the location exists
    path = _calendar_file(location_id, folder)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(asdict(calendar), ensure_ascii=False, indent=1), encoding="utf-8")


def load_calendar(location_id: str, folder: Path = LOCATIONS_FOLDER) -> Calendar:
    path = _calendar_file(location_id, folder)
    return read_calendar(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else Calendar()


def _calendar_file(location_id: str, folder: Path) -> Path:
    return folder / "calendars" / f"{location_id}.json"


# ---------------------------------------------------------------- networks

def list_networks(location_id: str, folder: Path = LOCATIONS_FOLDER) -> list[dict]:
    """The id, name and number of routes of each network saved for a location."""
    networks = _networks_folder(location_id, folder)
    summaries = []
    for network_id in list_ids(networks):
        network = load_network(location_id, network_id, folder)
        summaries.append({"id": network_id, "name": network.name, "routes": len(network.routes)})
    return summaries


def add_network(location_id: str, network: Network, folder: Path = LOCATIONS_FOLDER) -> str:
    """Save a new network and return its id."""
    location_file(location_id, folder)      # checks that the location exists
    networks = _networks_folder(location_id, folder)
    networks.mkdir(parents=True, exist_ok=True)
    network_id = _unused_id(network.name, networks)
    _write_network(networks / f"{network_id}.json", network)
    return network_id


def save_network(location_id: str, network_id: str, network: Network, folder: Path = LOCATIONS_FOLDER) -> None:
    _write_network(_network_file(location_id, network_id, folder), network)


def load_network(location_id: str, network_id: str, folder: Path = LOCATIONS_FOLDER) -> Network:
    return read_network(json.loads(_network_file(location_id, network_id, folder).read_text(encoding="utf-8")))


def delete_network(location_id: str, network_id: str, folder: Path = LOCATIONS_FOLDER) -> None:
    _network_file(location_id, network_id, folder).unlink()
    delete_world(location_id, network_id, folder)


def last_changed(location_id: str, network_id: str, folder: Path = LOCATIONS_FOLDER) -> tuple:
    """This is different whenever something that affects the live world has been saved."""
    files = [location_file(location_id, folder), _network_file(location_id, network_id, folder), _settings_file(location_id, folder),
             _calendar_file(location_id, folder)]
    return tuple(path.stat().st_mtime_ns if path.exists() else 0 for path in files)


def read_network(data: dict) -> Network:
    """Build a Network from plain dictionaries, either from a file or sent by the page."""
    routes = []
    for route in data["routes"]:
        if "shifts" not in route:
            route = _with_shifts(route)
        routes.append(Route(**{**route, "detours": [Detour(**detour) for detour in route.get("detours", [])],
                               "shifts": [Shift(**shift) for shift in route["shifts"]]}))
    garage = [VehicleType(**vehicle) for vehicle in data["garage"]] if "garage" in data else usual_garage()
    return Network(data["name"], [NetworkStop(**stop) for stop in data["stops"]], routes, garage,
                   dict(data.get("settings", {})), [Track(**track) for track in data.get("tracks", [])])


def _with_shifts(route: dict) -> dict:
    """Older files gave each route one type of vehicle, with one timetable or several periods."""
    old = {"mode", "vehicle", "first", "last", "every", "periods"}
    vehicle = route.get("vehicle", "large")
    shifts = [{"vehicle": vehicle, "start": period["start"], "end": period["end"], "count": period.get("buses"), "every": period.get("every")}
              for period in route.get("periods") or []]
    if not shifts:
        shifts = [{"vehicle": vehicle, "start": route.get("first", 360), "end": route.get("last", 1380), "every": route.get("every", 15)}]
    return {**{name: value for name, value in route.items() if name not in old}, "shifts": shifts}


def _write_network(path: Path, network: Network) -> None:
    path.write_text(json.dumps(asdict(network), ensure_ascii=False, indent=1), encoding="utf-8")


def _networks_folder(location_id: str, folder: Path) -> Path:
    return folder / "networks" / location_id


def _network_file(location_id: str, network_id: str, folder: Path) -> Path:
    """Where a network is saved. Raises KeyError if it doesn't exist."""
    location_file(location_id, folder)
    networks = _networks_folder(location_id, folder)
    if network_id not in list_ids(networks):
        raise KeyError(network_id)
    return networks / f"{network_id}.json"


# ---------------------------------------------------------------- live worlds

def save_world(location_id: str, network_id: str, data: dict, folder: Path = LOCATIONS_FOLDER) -> None:
    path = _world_file(location_id, network_id, folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def load_world(location_id: str, network_id: str, folder: Path = LOCATIONS_FOLDER) -> dict | None:
    path = _world_file(location_id, network_id, folder)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def delete_world(location_id: str, network_id: str, folder: Path = LOCATIONS_FOLDER) -> None:
    _world_file(location_id, network_id, folder).unlink(missing_ok=True)


def _world_file(location_id: str, network_id: str, folder: Path) -> Path:
    return folder / "worlds" / location_id / f"{network_id}.json"


# ---------------------------------------------------------------- file names

def list_ids(folder: Path = LOCATIONS_FOLDER) -> list[str]:
    return sorted(path.stem for path in folder.glob("*.json"))


def _unused_id(name: str, folder: Path) -> str:
    """Make a safe file name: "New York" becomes new-york, then new-york-2."""
    base = re.sub(r"[^\w]+", "-", name.lower()).strip("-_")[:60] or "location"
    taken = set(list_ids(folder))
    location_id, number = base, 2
    while location_id in taken:
        location_id = f"{base}-{number}"
        number += 1
    return location_id
