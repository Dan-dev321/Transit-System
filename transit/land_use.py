"""Decide what kind of place something is from its OpenStreetMap tags.

OpenStreetMap describes everything with key=value tags, such as amenity=school.
This file turns hundreds of possible tags into the few categories we need.
Turning a category into numbers of residents or jobs is a separate job (stage 2).
"""

HOME = "home"
SHOP = "shop"
OFFICE = "office"
INDUSTRY = "industry"
EDUCATION = "education"
HEALTH = "health"
LEISURE = "leisure"
TRANSPORT = "transport"
UNKNOWN = "unknown"     # a building that nobody has described yet

CATEGORIES = [HOME, SHOP, OFFICE, INDUSTRY, EDUCATION, HEALTH, LEISURE, TRANSPORT, UNKNOWN]

AMENITIES = {
    "school": EDUCATION, "college": EDUCATION, "university": EDUCATION,
    "kindergarten": EDUCATION, "childcare": EDUCATION,
    "hospital": HEALTH, "clinic": HEALTH, "doctors": HEALTH, "dentist": HEALTH,
    "pharmacy": HEALTH, "social_facility": HEALTH, "veterinary": HEALTH,
    "cafe": LEISURE, "pub": LEISURE, "bar": LEISURE, "restaurant": LEISURE,
    "fast_food": LEISURE, "cinema": LEISURE, "theatre": LEISURE,
    "nightclub": LEISURE, "library": LEISURE, "community_centre": LEISURE,
    "arts_centre": LEISURE, "place_of_worship": LEISURE,
    "marketplace": SHOP, "bank": SHOP, "post_office": SHOP, "fuel": SHOP,
    "car_rental": SHOP, "car_wash": SHOP,
    "townhall": OFFICE, "courthouse": OFFICE, "police": OFFICE,
    "fire_station": OFFICE, "studio": OFFICE,
    "bus_station": TRANSPORT, "ferry_terminal": TRANSPORT,
}

LEISURE_PLACES = {
    "park": LEISURE, "sports_centre": LEISURE, "fitness_centre": LEISURE,
    "stadium": LEISURE, "indoor_play": LEISURE, "ice_rink": LEISURE,
    "water_park": LEISURE, "bowling_alley": LEISURE,
}

VISITOR_PLACES = {
    ("tourism", "hotel"): LEISURE, ("tourism", "hostel"): LEISURE,
    ("tourism", "museum"): LEISURE, ("tourism", "attraction"): LEISURE,
    ("historic", "castle"): LEISURE,
}

BUILDINGS = {
    "house": HOME, "detached": HOME, "semidetached_house": HOME, "terrace": HOME,
    "bungalow": HOME, "residential": HOME, "apartments": HOME, "dormitory": HOME,
    "farm": HOME, "static_caravan": HOME,
    "retail": SHOP, "commercial": SHOP, "supermarket": SHOP, "kiosk": SHOP,
    "office": OFFICE, "public": OFFICE, "civic": OFFICE, "government": OFFICE,
    "industrial": INDUSTRY, "warehouse": INDUSTRY, "factory": INDUSTRY,
    "school": EDUCATION, "college": EDUCATION, "university": EDUCATION,
    "kindergarten": EDUCATION,
    "hospital": HEALTH,
    "train_station": TRANSPORT, "transportation": TRANSPORT,
    "hotel": LEISURE, "stadium": LEISURE, "sports_centre": LEISURE,
    "church": LEISURE, "cathedral": LEISURE, "mosque": LEISURE, "temple": LEISURE,
}

# Buildings nobody travels to by bus, so they are left out completely.
IGNORED_BUILDINGS = {
    "no", "garage", "garages", "carport", "shed", "roof", "hut", "greenhouse",
    "farm_auxiliary", "barn", "stable", "ruins", "construction", "service",
    "bridge", "toilets", "container",
}


# Background features to draw: (key, value) -> kind.
AREA_SCENERY = {
    ("natural", "water"): "water", ("waterway", "riverbank"): "water",
    ("natural", "wood"): "green", ("landuse", "forest"): "green",
    ("landuse", "recreation_ground"): "green", ("landuse", "village_green"): "green",
    ("landuse", "cemetery"): "green", ("leisure", "golf_course"): "green",
    ("landuse", "residential"): "homes-area", ("landuse", "retail"): "shops-area",
    ("landuse", "commercial"): "offices-area", ("landuse", "industrial"): "industry-area",
}
LINE_SCENERY = {
    ("waterway", "river"): "river", ("waterway", "canal"): "river",
    ("railway", "rail"): "railway", ("railway", "light_rail"): "railway",
    ("railway", "tram"): "tramway", ("highway", "pedestrian"): "walkway",
}

# What an undescribed building probably is, given the area it stands in.
AREA_CATEGORIES = {
    "homes-area": HOME, "shops-area": SHOP, "offices-area": OFFICE, "industry-area": INDUSTRY,
}

# Well-known kinds of place, whose names show before you zoom right in.
LANDMARKS = {
    "amenity=hospital": 1, "amenity=university": 1, "amenity=college": 1,
    "amenity=townhall": 1, "shop=mall": 1,
    "leisure=stadium": 1, "historic=castle": 1, "building=cathedral": 1,
    "building=train_station": 1,
    "amenity=school": 2, "amenity=library": 2, "amenity=bus_station": 2, "amenity=theatre": 2, "amenity=cinema": 2,
    "tourism=museum": 2, "tourism=attraction": 2, "leisure=park": 2,
    "leisure=sports_centre": 2, "shop=supermarket": 2, "shop=department_store": 2,
}


def scenery_kind(tags: dict) -> str | None:
    """Return the kind of scenery something is, or None if it isn't scenery."""
    # Leave out anything underground, and the sidings where trains are parked.
    if tags.get("tunnel", "no") != "no" or ("railway" in tags and "service" in tags):
        return None
    for (key, value), kind in {**AREA_SCENERY, **LINE_SCENERY}.items():
        if tags.get(key) == value:
            return kind
    return None


def stop_kind(tags: dict) -> str | None:
    """Return "train", "tram" or "bus" for a public transport stop, otherwise None."""
    if tags.get("railway") in ("station", "halt"):
        return "train"
    if tags.get("railway") == "tram_stop":
        return "tram"
    if tags.get("highway") == "bus_stop":
        return "bus"
    return None


def categorise(tags: dict) -> tuple[str, str] | None:
    """Return (category, tag) for a place, or None if it should be left out.

    The most specific tag wins. A building tagged both building=yes and
    amenity=school is recorded as a school.
    """
    amenity = tags.get("amenity")
    if amenity in AMENITIES:
        return AMENITIES[amenity], f"amenity={amenity}"

    leisure = tags.get("leisure")
    if leisure in LEISURE_PLACES:
        return LEISURE_PLACES[leisure], f"leisure={leisure}"

    # Any shop or office counts, unless it is empty.
    for key, category in (("shop", SHOP), ("office", OFFICE)):
        value = tags.get(key)
        if value in ("vacant", "no"):
            return None
        if value:
            return category, f"{key}={value}"

    for (key, value), category in VISITOR_PLACES.items():
        if tags.get(key) == value:
            return category, f"{key}={value}"

    building = tags.get("building")
    if building and building not in IGNORED_BUILDINGS:
        return BUILDINGS.get(building, UNKNOWN), f"building={building}"

    return None
