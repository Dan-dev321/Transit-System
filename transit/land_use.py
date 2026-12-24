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
UNKNOWN = "unknown"     # a building that nobody has described yet

CATEGORIES = [HOME, SHOP, OFFICE, INDUSTRY, EDUCATION, HEALTH, LEISURE, UNKNOWN]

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
}

LEISURE_PLACES = {
    "park": LEISURE, "sports_centre": LEISURE, "fitness_centre": LEISURE,
    "stadium": LEISURE, "indoor_play": LEISURE, "ice_rink": LEISURE,
    "water_park": LEISURE, "bowling_alley": LEISURE,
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
    "hotel": LEISURE, "stadium": LEISURE, "sports_centre": LEISURE,
    "church": LEISURE, "cathedral": LEISURE, "mosque": LEISURE, "temple": LEISURE,
}

# Buildings nobody travels to by bus, so they are left out completely.
IGNORED_BUILDINGS = {
    "no", "garage", "garages", "carport", "shed", "roof", "hut", "greenhouse",
    "farm_auxiliary", "barn", "stable", "ruins", "construction", "service",
    "bridge", "toilets", "container",
}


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

    building = tags.get("building")
    if building and building not in IGNORED_BUILDINGS:
        return BUILDINGS.get(building, UNKNOWN), f"building={building}"

    return None
