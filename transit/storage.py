"""Save locations as JSON files, so each one is only downloaded once."""
import json
import re
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path

from transit.coming_and_going import Settings
from transit.location import Location, Neighbourhood, Place, Road, Scenery, Stop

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
    path.write_text(json.dumps(asdict(settings)), encoding="utf-8")


def load_settings(location_id: str, folder: Path = LOCATIONS_FOLDER) -> Settings:
    path = _settings_file(location_id, folder)
    return Settings(**json.loads(path.read_text(encoding="utf-8"))) if path.exists() else Settings()


def _settings_file(location_id: str, folder: Path) -> Path:
    return folder / "settings" / f"{location_id}.json"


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
