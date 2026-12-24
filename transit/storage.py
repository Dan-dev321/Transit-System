"""Save locations as JSON files, so each one is only downloaded once."""
import json
import re
from dataclasses import asdict
from pathlib import Path

from transit.location import Location, Place, Road

LOCATIONS_FOLDER = Path(__file__).parent.parent / "data" / "locations"


def save_location(location: Location, folder: Path = LOCATIONS_FOLDER) -> str:
    """Write the location to a new file and return its id (the file name)."""
    folder.mkdir(parents=True, exist_ok=True)
    location_id = _unused_id(location.name, folder)
    text = json.dumps(asdict(location), ensure_ascii=False, separators=(",", ":"))
    (folder / f"{location_id}.json").write_text(text, encoding="utf-8")
    return location_id


def load_location(location_id: str, folder: Path = LOCATIONS_FOLDER) -> Location:
    """Read a saved location. Raises KeyError if there isn't one with this id."""
    if location_id not in list_ids(folder):
        raise KeyError(location_id)
    data = json.loads((folder / f"{location_id}.json").read_text(encoding="utf-8"))
    data["roads"] = [Road(**road) for road in data["roads"]]
    data["places"] = [Place(**place) for place in data["places"]]
    return Location(**data)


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
