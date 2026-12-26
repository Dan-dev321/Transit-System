"""Check that the live OpenStreetMap services work, one step at a time.

    python tools/try_openstreetmap.py
    python tools/try_openstreetmap.py "Galway, Ireland" 1500

Nothing is saved. Each step prints what came back, so you can see which one failed.
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))   # so `transit` can be found
from transit import openstreetmap as osm

place = sys.argv[1] if len(sys.argv) > 1 else "Kilkenny, Ireland"
radius_m = float(sys.argv[2]) if len(sys.argv) > 2 else 1000

try:
    print(f"1. Searching for {place!r}")
    matches = osm.search(place)
    if not matches:
        sys.exit("   Nothing found. Check the spelling.")
    lat, lon = matches[0]["lat"], matches[0]["lon"]
    print(f"   {matches[0]['full_name']} at {lat:.4f}, {lon:.4f}")

    print(f"2. Counting what is within {radius_m:.0f} m")
    print(f"   {osm.count_features(lat, lon, radius_m)}")

    print("3. Downloading it")
    location = osm.download_location(place, lat, lon, radius_m)
    print(f"   {len(location.roads)} roads, {sum(r.one_way for r in location.roads)} of them one-way")
    print(f"   {sum(g.homes for g in location.neighbourhoods)} homes in {len(location.neighbourhoods)} neighbourhoods")
    print(f"   {len(location.stops)} stops, scenery: {dict(Counter(s.kind for s in location.scenery))}")
    for category, number in Counter(p.category for p in location.places).most_common():
        print(f"   {number:6} {category}")
except osm.OpenStreetMapError as error:
    sys.exit(f"   Stopped: {error}")
