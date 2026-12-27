# How stage 1 works

Stage 1 turns "Kilkenny, 2 km" into a few lists:

- **roads**, split at every junction
- **neighbourhoods**, which are groups of homes
- **places**, such as shops, schools and offices
- **stops**, where buses and trains already call
- **scenery**, such as rivers and railways, which only makes the map recognisable

Every later stage uses only those lists, so it won't matter whether they came from a file or a live download.

## The path through the code

    the page (web/static/js)
        │  "download this circle"
    web/server.py                 checks the request and passes it on
        │
    transit/openstreetmap.py      asks OpenStreetMap for the raw data
        │
    transit/osm_parser.py         turns the raw data into Road and Place objects
        │        ├── transit/geometry.py    lengths and areas
        │        ├── transit/osm_shapes.py  joins outlines that arrive in pieces
        │        ├── transit/coast.py       works out where the sea is
        │        └── transit/land_use.py    "amenity=school" becomes "education"
    transit/surroundings.py       works out what undescribed buildings are for
    transit/neighbourhoods.py     groups homes together
        │
    transit/storage.py            saves the result in data/locations

A good reading order is `location.py` (the shape of the data), `geometry.py`, `land_use.py`, `osm_parser.py`, then `openstreetmap.py`.

## The ideas worth understanding

### Degrees are not distances

Positions arrive as latitude and longitude in degrees. A degree of latitude is always about 111.2 km. A degree of longitude shrinks towards the poles, because the lines meet there: its length is 111.2 × cos(latitude) km. At Kilkenny (52.65° N) that is about 67.5 km.

`to_metres` uses this to flatten the map: `east = Δlon × 111,195 × cos(lat)` and `north = Δlat × 111,195`. After that, distance is just Pythagoras. The Earth is curved, so this is an approximation, but the error is tiny over a city.

### Roads form a graph

A road network is a graph in the mathematical sense: junctions are vertices and roads are edges. In OpenStreetMap a single line may run the whole length of a street, past many side roads. A bus must be able to turn at each one, so `parse_roads` cuts the line wherever a point is shared with another road.

One-way streets make it a *directed* graph. `Road.start` and `Road.end` record the direction, which stage 3 will use to find routes. Your original code let buses drive both ways along every street.

### Cutting roads at the circle

A road that crosses the edge has to stop exactly there. Any point on the straight line from **a** to **b** can be written **a** + t(**b** − **a**), with t between 0 and 1. It lies on the circle when its distance from the centre equals the radius r. Squaring that gives a quadratic in t:

    |b − a|² t² + 2 a·(b − a) t + |a|² − r² = 0

The two solutions are where the line enters and leaves, so the part to keep is between them. If the discriminant is negative, the line misses the circle. This is `_part_inside_circle` in `geometry.py`. The new road end isn't a real junction, so it gets a negative id.

Buildings and lakes aren't cut. The map lays a sheet with a round hole in it over the top, which hides whatever sticks out.

### What is this building for?

Most buildings in OpenStreetMap are only tagged `building=yes`. `surroundings.py` looks for evidence, best first:

1. What is inside it? A building with two shops and a café is probably shops.
2. Whose grounds is it in? A building on a school's site is probably part of the school.
3. What is the neighbourhood? A building in an industrial estate is probably industry.

Anything decided this way has `guessed` set to true. A building with no evidence stays grey.

To test whether a point is inside a shape, `is_inside_polygon` draws a line outwards from it and counts how many edges it crosses. An odd number means it started inside. Doing that for every building and every shop would take far too long, so `PointIndex` first sorts the points into a grid and only checks nearby squares.

### Grouping homes

Kilkenny has about 11,000 homes, and in a test they became about 560 neighbourhoods. `neighbourhoods.py` does it in three steps:

1. Find the nearest named street to each home.
2. Grow every home outwards by 24 m. Homes that then overlap, and share a street, become one group.
3. Add any group of fewer than 6 homes to the nearest larger one, if it is within 150 m.

Each neighbourhood keeps its number of homes, their total floor area and an outline. The number counts buildings, so a block of flats is one. Stage 2 will use floor area to allow for that. The separate house shapes are kept only for drawing when you zoom in. Change `JOIN_M` to get larger or smaller neighbourhoods. The shape work is done by a library called Shapely.

### Finding the sea

OpenStreetMap only stores the coast as a line, always with land on the left and water on the right. `coast.py` follows the coast to the edge of the circle, turns right along the edge until the next coast, and repeats until it is back at the start. That path is the outline of the sea.

### Size matters more than radius

Five kilometres of countryside is small, and five kilometres of London is huge. The slider gives an early warning based on radius, but **Check size** counts the actual roads and places. In a test with copies of Kilkenny, 63,000 places took about 12 seconds to process and 2 seconds to open. 200,000 took about 43 seconds and 5 seconds. The download itself comes on top of that. That's where the limits of 60,000 and 200,000 in `area_size.py` come from. Change them to suit your computer.

## How the map is drawn

The page draws the open location entirely from its own data, with no background map. That's why there are no house numbers, and why nothing outside the circle is loaded.

- `js/geojson.js` converts a location into the format the map library reads
- `js/layers.js` lists the names and colours
- `js/icons.js` draws the symbols on landmarks and stops
- `js/map.js` says how each thing looks at each zoom level

It shows more as you zoom in:

| Zoom | What you see |
|---|---|
| Far out | Rivers, railways, main roads, neighbourhoods, stations and the best-known landmarks |
| Closer | Every building in the colour of its purpose, street names, and landmarks such as schools and supermarkets |
| Closest | Separate houses, side street names, bus stops and every named shop |

The world map only appears while you pick a new location.

## What changed from the original

| Original | Now |
|---|---|
| Only worked with one pair of Kilkenny files | Any location, in one format |
| Loader depended on field names `d4` and `d5` inside the file | Reads data by name |
| One-way streets ignored | Direction is stored |
| Data, categories and resident numbers mixed together in `data.py` | Categories in `land_use.py`; numbers come in stage 2 |

## Things to know about the data

- It is only as good as the volunteers' mapping. Some towns have every building described, and others have very few.
- Some places appear more than once. A school may be mapped as grounds and again as each building. The map names it once, but stage 2 must also avoid counting its pupils twice.
- A saved file has a `format` number. If the app gains new kinds of data, older files are recognised and you are asked to download them again.

## Check your understanding

1. Hide **Neighbourhoods** on the map. Where are the jobs clustered, and what does that suggest about the first bus route?
2. In `tests/sample_osm.py`, why does the made-up town produce three roads and not two?
3. Add a tag to `land_use.py` (for example `"amenity": "ice_cream"` as leisure) and write a test for it.
4. Change `JOIN_M` to 12 and then to 50, downloading again each time. What happens to the neighbourhoods, and which would suit planning bus stops?
5. What would go wrong if `to_metres` left out the cosine?
