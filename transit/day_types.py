"""What people do on a particular kind of day.

A day is a list of purposes. Each one says how likely each group is to make an outing
for that reason, how far people tend to go, and when they leave and come back.

This describes a typical weekday. Weekends, holidays and events are changes to it, see
calendar.py.
"""
from dataclasses import dataclass

from transit.assumptions import OTHER, RETIRED, STUDENT, WORKER

# These names are used elsewhere to link a purpose to the places that serve it.
WORK, STUDY, SHOPPING, LEISURE_TRIPS, HEALTH_TRIPS, VISITING = (
    "work", "study", "shopping", "leisure", "health", "visiting")


def by_hour(weights: dict[int, float]) -> list[float]:
    """Turn {8: 3, 9: 1} into 24 shares that add up to 1: 75% at 8:00, 25% at 9:00."""
    total = sum(weights.values())
    return [weights.get(hour, 0) / total for hour in range(24)]


@dataclass(frozen=True)
class Purpose:
    id: str
    label: str
    outings: dict[str, float]       # group -> average outings per person on this day
    usual_distance_m: float         # people become much less willing to go further than this
    leaving: list[float]            # share of people setting off in each hour
    returning: list[float]          # share of people coming back in each hour


@dataclass(frozen=True)
class DayType:
    id: str
    label: str
    purposes: list[Purpose]


WEEKDAY = DayType("weekday", "Typical weekday", [
    Purpose(WORK, "Work",
            outings={WORKER: 0.65},     # the rest are off, part-time or working from home
            usual_distance_m=3000,
            leaving=by_hour({5: 1, 6: 5, 7: 18, 8: 34, 9: 14, 10: 4, 11: 2, 12: 4, 13: 5, 14: 4, 15: 2, 16: 2, 17: 2, 18: 2, 21: 1}),
            returning=by_hour({0: 1, 6: 1, 7: 1, 12: 5, 13: 5, 14: 5, 15: 7, 16: 14, 17: 30, 18: 17, 19: 6, 20: 3, 21: 3, 22: 2})),
    Purpose(STUDY, "School and college",
            outings={STUDENT: 0.90},
            usual_distance_m=1500,
            leaving=by_hour({7: 8, 8: 70, 9: 15, 10: 3, 11: 2, 13: 2}),
            returning=by_hour({12: 4, 13: 10, 14: 25, 15: 38, 16: 16, 17: 5, 18: 2})),
    Purpose(SHOPPING, "Shopping",
            outings={WORKER: 0.15, STUDENT: 0.08, RETIRED: 0.35, OTHER: 0.30},
            usual_distance_m=1500,
            leaving=by_hour({8: 2, 9: 7, 10: 13, 11: 14, 12: 11, 13: 10, 14: 10, 15: 9, 16: 8, 17: 7, 18: 6, 19: 3}),
            returning=by_hour({9: 3, 10: 8, 11: 12, 12: 13, 13: 11, 14: 11, 15: 11, 16: 10, 17: 8, 18: 7, 19: 4, 20: 2})),
    Purpose(LEISURE_TRIPS, "Leisure",
            outings={WORKER: 0.20, STUDENT: 0.25, RETIRED: 0.25, OTHER: 0.25},
            usual_distance_m=2000,
            leaving=by_hour({9: 2, 10: 5, 11: 6, 12: 9, 13: 7, 14: 7, 15: 7, 16: 8, 17: 11, 18: 15, 19: 14, 20: 7, 21: 2}),
            returning=by_hour({0: 2, 11: 3, 12: 4, 13: 7, 14: 8, 15: 7, 16: 8, 17: 8, 18: 9, 19: 10, 20: 11, 21: 12, 22: 8, 23: 4})),
    Purpose(HEALTH_TRIPS, "Health",
            outings={WORKER: 0.03, STUDENT: 0.02, RETIRED: 0.08, OTHER: 0.08},
            usual_distance_m=3000,
            leaving=by_hour({8: 8, 9: 18, 10: 18, 11: 14, 12: 7, 13: 10, 14: 12, 15: 9, 16: 4}),
            returning=by_hour({9: 6, 10: 15, 11: 18, 12: 14, 13: 8, 14: 11, 15: 12, 16: 11, 17: 5})),
    # People from outside who come for the shops, food and sights. How many there are is
    # set in coming_and_going.py, so no group of residents makes these outings.
    Purpose(VISITING, "Visitors",
            outings={},
            usual_distance_m=3000,
            leaving=by_hour({8: 2, 9: 8, 10: 18, 11: 20, 12: 15, 13: 12, 14: 9, 15: 5, 16: 3, 17: 3, 18: 3, 19: 2}),
            returning=by_hour({12: 3, 13: 6, 14: 9, 15: 14, 16: 18, 17: 18, 18: 10, 19: 6, 20: 5, 21: 6, 22: 4, 23: 1})),
])

DAY_TYPES = {day.id: day for day in [WEEKDAY]}

# At weekends people go out later, whatever the reason. Purposes that aren't here keep the
# weekday hours. Each is (leaving, returning).
WEEKEND_HOURS = {
    SHOPPING: (by_hour({9: 4, 10: 10, 11: 16, 12: 17, 13: 16, 14: 14, 15: 11, 16: 7, 17: 4, 18: 1}),
               by_hour({10: 3, 11: 7, 12: 11, 13: 14, 14: 16, 15: 16, 16: 14, 17: 10, 18: 6, 19: 3})),
    LEISURE_TRIPS: (by_hour({9: 3, 10: 7, 11: 10, 12: 12, 13: 12, 14: 10, 15: 7, 16: 6, 17: 7, 18: 9, 19: 9, 20: 6, 21: 2}),
                    by_hour({0: 5, 1: 2, 11: 3, 12: 6, 13: 8, 14: 9, 15: 10, 16: 11, 17: 10, 18: 7, 19: 5, 20: 5, 21: 6, 22: 7, 23: 6})),
    VISITING: (by_hour({9: 5, 10: 14, 11: 20, 12: 20, 13: 15, 14: 10, 15: 6, 16: 3, 17: 3, 18: 3, 19: 1}),
               by_hour({12: 2, 13: 5, 14: 9, 15: 14, 16: 19, 17: 19, 18: 12, 19: 6, 20: 5, 21: 4, 22: 3, 23: 2})),
}
