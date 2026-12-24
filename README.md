# Transit System

Choose anywhere in the world, design a public transport network for it, and watch how well it works.

The project is being built in stages:

1. **Location data** (done): find a place, choose a radius, and see its roads and buildings
2. Demand: estimate who lives where and when they travel
3. Network and simulation: stops, routes, buses and passengers
4. Sandbox mode: draw routes on the map and watch them run
5. Game mode: money, fares and goals

## Run it

You need Python 3.10 or newer.

    pip install -r requirements.txt
    python run.py

Your browser opens with the Kilkenny example. To remove a saved location, delete its file from `data/locations`.

## Where things are

| Folder | What it does |
|---|---|
| `transit/` | The simulator. Plain Python that knows nothing about the website |
| `web/` | A small server (`server.py`) and the page it shows (`static/`) |
| `data/locations/` | One JSON file for each saved location |
| `tests/` | Run with `pip install -r requirements-dev.txt`, then `python -m pytest` |
| `tools/` | Scripts you run by hand |
| `docs/` | [How stage 1 works](docs/stage-1-location-data.md) and [using live OpenStreetMap data](docs/openstreetmap.md) |

## Credits

Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, available under the Open Database Licence. The map uses [Leaflet](https://leafletjs.com) and the Overpass typeface; their licences are in `web/static/vendor`.
