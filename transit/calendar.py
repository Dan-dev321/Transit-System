"""What kind of day it is, and what is on.

A typical weekday is the starting point. Every other kind of day is a set of percentages of
it: on a bank holiday, perhaps 30% of the usual trips to work and none to school. An event
is something at one place that people travel to especially, see event_travel.py.

A calendar belongs to a location, so that every plan for it can be put through the same day.
Day 1 is a Monday.
"""
from dataclasses import dataclass, field

from transit.day_types import (
    HEALTH_TRIPS, LEISURE_TRIPS, SHOPPING, STUDY, VISITING, WEEKDAY, WEEKEND_HOURS, WORK, Purpose,
)
from transit.settings import is_number

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MOST_PERCENT = 1000
MOST_PEOPLE = 500_000


@dataclass
class DayKind:
    """Percentages of a typical weekday's trips, for each purpose."""
    name: str
    factors: dict[str, float]
    weekend_hours: bool = False     # whether people go out later, as they do at weekends

    def hours(self, purpose: Purpose) -> tuple[list[float], list[float]]:
        """The share of people setting off and coming back in each hour."""
        if self.weekend_hours and purpose.id in WEEKEND_HOURS:
            return WEEKEND_HOURS[purpose.id]
        return purpose.leaving, purpose.returning


def percentages(work, study, shopping, leisure, health, visiting) -> dict[str, float]:
    return {WORK: work, STUDY: study, SHOPPING: shopping, LEISURE_TRIPS: leisure, HEALTH_TRIPS: health, VISITING: visiting}


def usual_days() -> dict[str, DayKind]:
    """Rough guesses for an ordinary week."""
    return {
        "weekday": DayKind("Weekday", percentages(100, 100, 100, 100, 100, 100)),
        "saturday": DayKind("Saturday", percentages(35, 0, 130, 140, 25, 150), True),
        "sunday": DayKind("Sunday", percentages(20, 0, 85, 135, 10, 130), True),
    }


@dataclass
class When:
    """Either one day, perhaps with more after it, or the same days every week."""
    day: int | None = None          # counting from day 1
    lasts: int = 1                  # days
    weekdays: list[int] = field(default_factory=list)       # 0 is Monday

    def includes(self, day: int) -> bool:
        if self.day is not None:
            return self.day <= day < self.day + self.lasts
        return day >= 1 and (day - 1) % 7 in self.weekdays


@dataclass
class SpecialDay:
    """A holiday, or anything else that changes the whole day."""
    id: str
    kind: DayKind
    when: When


@dataclass
class Place:
    name: str
    lat: float
    lon: float


@dataclass
class Event:
    id: str
    name: str
    place: Place
    when: When
    start: int                      # minutes after midnight
    end: int
    outside: float                  # people coming from outside the area
    locals: float                   # residents who go
    diverted: float = 50            # % of those residents who go instead of shopping or leisure
    by_train: float = 10            # % of the people from outside
    by_park_and_ride: float = 20    # % of them who park at the edge and then need a bus
    park_and_ride: Place | None = None      # None means by the stop furthest from the event
    arrive_over: int = 90           # minutes before the start that people begin to arrive
    leave_over: int = 30            # minutes after the end until the last people leave
    parking: float = 15             # extra minutes that driving there feels like, because of the crowd

    @property
    def people(self) -> float:
        return self.outside + self.locals


@dataclass
class Calendar:
    usual: dict[str, DayKind] = field(default_factory=usual_days)
    special: list[SpecialDay] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)

    def kind_of(self, day: int) -> DayKind:
        """Special days replace the usual one. If two fall together, the later in the list wins."""
        for special in reversed(self.special):
            if special.when.includes(day):
                return special.kind
        weekday = (day - 1) % 7
        return self.usual["saturday" if weekday == 5 else "sunday" if weekday == 6 else "weekday"]

    def events_on(self, day: int) -> list[Event]:
        return [event for event in self.events if event.when.includes(day)]


# ---------------------------------------------------------------- examples to start from

SPECIAL_EXAMPLES = [
    DayKind("Bank holiday", percentages(25, 0, 90, 150, 10, 150), True),
    DayKind("School holiday", percentages(85, 0, 115, 130, 100, 130)),
    DayKind("Festival day", percentages(80, 90, 160, 220, 100, 400), True),
    DayKind("Snow day", percentages(45, 0, 35, 25, 30, 10)),
    DayKind("Everyone goes out", percentages(150, 150, 200, 200, 150, 300)),
]

# `suits` lists OpenStreetMap tags of the kinds of place that each could be held at.
EVENT_EXAMPLES = [
    {"name": "Match", "suits": ["leisure=stadium", "leisure=sports_centre", "leisure=pitch"],
     "start": 15 * 60, "end": 16 * 60 + 45, "outside": 8000, "locals": 4000, "diverted": 60,
     "by_train": 15, "by_park_and_ride": 30, "arrive_over": 90, "leave_over": 25, "parking": 25, "weekday": 6},
    {"name": "School open day", "suits": ["amenity=school", "amenity=college", "amenity=university"],
     "start": 10 * 60, "end": 14 * 60, "outside": 300, "locals": 900, "diverted": 30,
     "by_train": 5, "by_park_and_ride": 0, "arrive_over": 60, "leave_over": 90, "parking": 10, "weekday": 5},
    {"name": "Concert", "suits": ["leisure=park", "leisure=stadium", "amenity=arts_centre", "amenity=theatre", "historic=castle"],
     "start": 20 * 60, "end": 23 * 60, "outside": 5000, "locals": 3000, "diverted": 40,
     "by_train": 10, "by_park_and_ride": 40, "arrive_over": 120, "leave_over": 30, "parking": 20, "weekday": 5},
    {"name": "Market", "suits": ["amenity=marketplace", "place=square", "historic=castle", "leisure=park"],
     "start": 9 * 60, "end": 15 * 60, "outside": 800, "locals": 2500, "diverted": 80,
     "by_train": 5, "by_park_and_ride": 10, "arrive_over": 30, "leave_over": 60, "parking": 10, "weekday": 5},
]


# ---------------------------------------------------------------- reading and checking

def read_calendar(data: dict) -> Calendar:
    """Build a Calendar from plain dictionaries, either from a file or sent by the page."""
    def place(value):
        return Place(**value) if value else None
    return Calendar(
        {name: DayKind(**kind) for name, kind in data["usual"].items()},
        [SpecialDay(day["id"], DayKind(**day["kind"]), When(**day["when"])) for day in data["special"]],
        [Event(**{**event, "place": Place(**event["place"]), "when": When(**event["when"]),
                  "park_and_ride": place(event.get("park_and_ride"))}) for event in data["events"]],
    )


def find_mistake(calendar: Calendar) -> str | None:
    """A reason this calendar can't be used, or None if it is fine."""
    if set(calendar.usual) != set(usual_days()):
        return "The week needs a weekday, a Saturday and a Sunday."
    for kind in [*calendar.usual.values(), *(day.kind for day in calendar.special)]:
        if not _is_name(kind.name):
            return "Every kind of day needs a name."
        if set(kind.factors) != {purpose.id for purpose in WEEKDAY.purposes} or not all(_within(value, 0, MOST_PERCENT) for value in kind.factors.values()):
            return f"{kind.name}: each percentage must be from 0 to {MOST_PERCENT}."
    for ids in ([day.id for day in calendar.special], [event.id for event in calendar.events]):
        if len(set(ids)) != len(ids):
            return "Two events or days have the same id."
    for name, when in [*((day.kind.name, day.when) for day in calendar.special), *((event.name, event.when) for event in calendar.events)]:
        if when.day is None and not when.weekdays:
            return f"Choose when {name} happens."
        if when.day is not None and not (_is_whole(when.day, 1, 100_000) and _is_whole(when.lasts, 1, 366)):
            return f"{name} must start on day 1 or later, and last from 1 to 366 days."
        if not all(_is_whole(day, 0, 6) for day in when.weekdays):
            return f"{name} has an unknown day of the week."
    return next((mistake for event in calendar.events if (mistake := _find_event_mistake(event))), None)


def _find_event_mistake(event: Event) -> str | None:
    if not _is_name(event.name):
        return "Every event needs a name."
    for place in filter(None, (event.place, event.park_and_ride)):
        if not (_is_name(place.name) and _within(place.lat, -90, 90) and _within(place.lon, -180, 180)):
            return f"Choose where {event.name} is."
    if not (_is_whole(event.start, 0, 24 * 60 - 1) and _is_whole(event.end, 1, 2 * 24 * 60) and event.start < event.end <= event.start + 24 * 60):
        return f"{event.name} must end after it starts, within a day."
    if not (_within(event.outside, 0, MOST_PEOPLE) and _within(event.locals, 0, MOST_PEOPLE)):
        return f"{event.name} can have up to {MOST_PEOPLE:,} people of each kind."
    shares = (event.diverted, event.by_train, event.by_park_and_ride)
    if not all(_within(share, 0, 100) for share in shares) or event.by_train + event.by_park_and_ride > 100:
        return f"{event.name}: the people coming by train and by park and ride can't add up to more than 100%."
    if not (_is_whole(event.arrive_over, 1, 600) and _is_whole(event.leave_over, 1, 600) and _within(event.parking, 0, 240)):
        return f"{event.name}: people can take from 1 to 600 minutes to arrive or leave."
    return None


def _is_name(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _within(value, least, most) -> bool:
    return is_number(value) and least <= value <= most


def _is_whole(value, least, most) -> bool:
    return isinstance(value, int) and _within(value, least, most)
