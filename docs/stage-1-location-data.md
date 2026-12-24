# How stage 1 works

Stage 1 turns "Kilkenny, 2 km" into two lists: **roads** and **places**. Every later stage uses only those lists, so it won't matter whether they came from a file or a live download.

## The path through the code

    the page (web/static/js)
        │  "download this circle"
    web/server.py                 checks the request and passes it on
        │
    transit/openstreetmap.py      asks OpenStreetMap for the raw data
        │
    transit/osm_parser.py         turns the raw data into Road and Place objects
        │        ├── transit/geometry.py    lengths and areas
        │        └── transit/land_use.py    "amenity=school" becomes "education"
    transit/storage.py            saves the result in data/locations

A good reading order is `location.py` (the shape of the data), `geometry.py`, `land_use.py`, `osm_parser.py`, then `openstreetmap.py`.

## The ideas worth understanding

### Degrees are not distances

Positions arrive as latitude and longitude in degrees. A degree of latitude is always about 111.2 km. A degree of longitude shrinks towards the poles, because the lines meet there: its length is 111.2 × cos(latitude) km. At Kilkenny (52.65° N) that is about 67.5 km.

`to_metres` uses this to flatten the map: `east = Δlon × 111,195 × cos(lat)` and `north = Δlat × 111,195`. After that, distance is just Pythagoras. The Earth is curved, so this is an approximation, but the error is tiny over a city.

### Roads form a graph

A road network is a graph in the mathematical sense: junctions are vertices and roads are edges. In OpenStreetMap a single line may run the whole length of a street, past many side roads. A bus must be able to turn at each one, so `parse_roads` cuts the line wherever a point is shared with another road.

One-way streets make it a *directed* graph. `Road.start` and `Road.end` record the direction, which stage 3 will use to find routes. Your original code let buses drive both ways along every street.

### Building areas

`polygon_area_m2` uses the shoelace formula, which adds up `x₁y₂ − x₂y₁` around the outline and halves it. Outside Kilkenny, many buildings are only tagged `building=yes`, with no hint of whether they are homes or offices. Their size and position will help stage 2 make a sensible guess.

### Size matters more than radius

Five kilometres of countryside is small, and five kilometres of London is huge. The slider gives an early warning based on radius, but **Check size** counts the actual roads and places. In a test with copies of Kilkenny, 65,000 places took about 3 seconds to open and 205,000 took about 7. That's where the limits of 60,000 and 200,000 in `area_size.py` come from. Change them to suit your computer.

## What changed from the original

| Original | Now |
|---|---|
| Only worked with one pair of Kilkenny files | Any location, in one format |
| Loader depended on field names `d4` and `d5` inside the file | Reads data by name |
| One-way streets ignored | Direction is stored |
| Data, categories and resident numbers mixed together in `data.py` | Categories in `land_use.py`; numbers come in stage 2 |

## Things to know about the Kilkenny file

- It was converted from your original files by `tools/convert_kilkenny.py`. They covered a rough square, so the 4.1 km circle is drawn around everything and looks partly empty.
- It has no building sizes, because the originals stored each building as a single point. A fresh download will have them.
- Some places appear twice. St Kieran's College is listed once as a site and once as part of it. The original gave each one 350 pupils, so its total of 10,350 is probably too high. Stage 2 needs to deal with this.

## Check your understanding

1. Hide **Homes** on the map. Where are the jobs clustered, and what does that suggest about the first bus route?
2. In `tests/sample_osm.py`, why does the made-up town produce three roads and not two?
3. Add a tag to `land_use.py` (for example `"amenity": "ice_cream"` as leisure) and write a test for it.
4. What would go wrong if `to_metres` left out the cosine?
