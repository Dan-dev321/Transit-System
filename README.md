# Transit System

Choose anywhere in the world, design a public transport network for it, and watch how well it works.

The project is being built in stages:

1. **Location data** (done): find a place, choose a radius, and see its roads, neighbourhoods, buildings and landmarks
2. **Demand** (done): estimate who lives where, and where and when they travel
3. Network and simulation
   - **Stops, routes and timetables** (done): draw them on the map
   - **Passengers** (done): who uses the network, and who is left out
   - **Watch, Edit, Settings and the Garage** (done): look without changing anything, or edit without the figures
   - **Live world** (done): buses and passengers moving, day after day, while you make changes
   - 3D buses and buildings
4. Sandbox mode: compare plans side by side
5. Game mode: a budget that runs on from day to day, and goals

## Run it

You need Python 3.10 or newer.

    pip install -r requirements.txt
    python run.py

Your browser opens with a world map. Search for a place or click the map, choose a radius and press **Download**. The green sign opens your locations and plans. To remove a location, press the × beside it.

| Mode | What it's for |
|---|---|
| **Watch** | Looking around. Click a route or stop to read about it. Nothing can be altered |
| **Edit** | Drawing routes and moving stops. The bar at the bottom shows the effect in one line |

## Where things are

| Folder | What it does |
|---|---|
| `transit/` | The simulator. Plain Python that knows nothing about the website |
| `web/` | A small server (`server.py`) and the page it shows (`static/`) |
| `data/locations/` | One JSON file for each saved location, with its networks and settings in folders beside it |
| `tests/` | Run with `pip install -r requirements-dev.txt`, then `python -m pytest` |
| `tools/` | Scripts you run by hand |
| `docs/` | [How stage 1 works](docs/stage-1-location-data.md), [how stage 2 works](docs/stage-2-demand.md), how stage 3 works ([routes](docs/stage-3-network.md), [passengers](docs/stage-3-passengers.md), [settings and screens](docs/stage-3-settings.md), [the live world](docs/stage-3-live-world.md)), and [using live OpenStreetMap data](docs/openstreetmap.md) |

## Credits

Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, available under the Open Database Licence. The map uses [MapLibre](https://maplibre.org) and the Overpass typeface; their licences are in `web/static/vendor`.
