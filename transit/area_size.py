"""Warn people before they download an area that will be slow."""

MIN_RADIUS_M = 500
MAX_RADIUS_M = 30_000
LARGE_RADIUS_M = 5_000      # the slider warns from here, before anything is counted

SLOW_FEATURES = 60_000
VERY_SLOW_FEATURES = 200_000


def assess_size(roads: int, places: int) -> dict:
    """Judge an area by how much is in it, not by its radius.

    Five kilometres of countryside is tiny and five kilometres of London is huge,
    so the number of roads and places is a much fairer test than distance.
    """
    total = roads + places
    if total >= VERY_SLOW_FEATURES:
        level = "very-slow"
        advice = ("The download may fail, and the map will be slow to open. "
                  "Choose a smaller radius unless you really need all of it.")
    elif total >= SLOW_FEATURES:
        level = "slow"
        advice = "The download may take a few minutes, and the map will take a few seconds to open."
    else:
        level = "fine"
        advice = "This is a comfortable size."
    return {"level": level, "advice": advice, "roads": roads, "places": places}
