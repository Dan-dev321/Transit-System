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
   - **Events** (done): weekends, holidays, and matches that fill the town
   - **3D** (done): a tilting map with solid buildings and models of the vehicles
   - **Trams, overground and underground** (done): lay tracks along streets, over fields or in tunnels
4. Sandbox mode: compare plans side by side
5. Game mode: a budget that runs on from day to day, and goals

## Run it

You need Python 3.10 or newer.

    pip install -r requirements.txt
    python run.py

Your browser opens with a world map. Search for a place or click the map, choose a radius and press **Download**. The green sign opens your locations and plans, and a bin removes one.

The bar at the top holds everything you always need: what you are doing (eye, pencil or calendar), the clock, today's money, results and settings. Point at a symbol to see its name. What the map shows, such as **3D**, is under the zoom buttons.

| Mode | What it's for |
|---|---|
| Eye: **Watch** | Looking around. Click a route or stop to read about it. Nothing can be altered |
| Pencil: **Edit** | Drawing routes and moving stops. The bar at the bottom shows the effect in one line |
| Calendar: **Events** | Stress testing: a match, a bank holiday, a snow day, or anything you make up |

## Where things are

| Folder | What it does |
|---|---|
| `transit/` | The simulator. Plain Python that knows nothing about the website |
| `web/` | A small server (`server.py`) and the page it shows (`static/`) |
| `data/locations/` | One JSON file for each saved location, with its networks, settings and events in folders beside it |
| `tests/` | Run with `pip install -r requirements-dev.txt`, then `python -m pytest` |
| `tools/` | Scripts you run by hand |
| `docs/` | [How stage 1 works](docs/stage-1-location-data.md), [how stage 2 works](docs/stage-2-demand.md), how stage 3 works ([routes](docs/stage-3-network.md), [passengers](docs/stage-3-passengers.md), [settings and screens](docs/stage-3-settings.md), [the live world](docs/stage-3-live-world.md), [events](docs/stage-3-events.md), [3D](docs/stage-3-3d.md), [trams and trains](docs/stage-3-tracks.md)), and [using live OpenStreetMap data](docs/openstreetmap.md) |

## Credits

Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, available under the Open Database Licence. The map uses [MapLibre](https://maplibre.org), [three.js](https://threejs.org) and the Overpass typeface; their licences are in `web/static/vendor`.
