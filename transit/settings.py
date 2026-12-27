"""Every number that can be changed on the Settings page.

There are two kinds, and "belongs_to" says which:
  plan    decisions the operator makes, such as fares. Saved with a network, so two plans
          for one town can be compared.
  place   facts about the town and its people, such as traffic. Shared by all its plans.

To add another, put it in SETTINGS and read it with rules.<its id> where it is needed. The
page builds itself from this list, so it doesn't have to change.

Vehicles are described in vehicles.py, because each network can have several.
"""
import math
from dataclasses import dataclass
from types import SimpleNamespace

from transit import assumptions as guess
from transit.day_types import WEEKDAY

PLAN, PLACE = "plan", "place"
# Few people need more than a handful of settings, so each page only adds to the one before.
PAGES = EVERYDAY, ADVANCED, EVERYTHING = "everyday", "advanced", "everything"


@dataclass(frozen=True)
class Setting:
    id: str
    label: str
    group: str                      # the heading it goes under
    belongs_to: str
    default: float
    least: float
    most: float
    step: float
    unit: str = ""
    hint: str = ""
    page: str = "everything"        # the simplest page it is on, see PAGES
    fitted: bool = False            # chosen so that the model matches Kilkenny's real buses
    choices: tuple = ()             # (value, label) pairs to show as buttons, not a number


TICKETS, COSTS, BUILDING, WILLING, DEMAND, DRIVING, PATIENCE = (
    "Ticket prices", "Running costs", "Building costs", "Willingness to use public transport",
    "How many people travel", "Driving and traffic", "Patience and boarding")

# The larger pages have a heading for each group, in this order.
SETTINGS = [
    Setting("fare", "Ticket price", TICKETS, PLAN, guess.FARE, 0, 20, 0.05, "€",
            "For a whole journey, including any changes.", page=EVERYDAY),
    Setting("student_fare", "Pupils and students pay", TICKETS, PLAN, guess.STUDENT_FARE, 0, 100, 5, "% of full price", page=ADVANCED),
    Setting("retired_fare", "Retired people pay", TICKETS, PLAN, guess.RETIRED_FARE, 0, 100, 5, "% of full price", page=ADVANCED),
    Setting("peak_fare", "Rush hour price", TICKETS, PLAN, 100, 0, 300, 5, "% of usual price",
            "From 07:00 to 09:00 and 16:00 to 18:00.", page=ADVANCED),

    Setting("fuel_price", "Fuel price", COSTS, PLACE, guess.FUEL_PRICE, 0, 10, 0.05, "€ a litre",
            "Affects your vehicles, and people who drive.", page=ADVANCED),
    Setting("power_price", "Electricity price", COSTS, PLACE, guess.POWER_PRICE, 0, 5, 0.01, "€ a kWh",
            "For trams and trains.", page=ADVANCED),
    Setting("driver_cost", "Driver and staff", COSTS, PLAN, guess.DRIVER_COST, 0, 200, 1, "€ an hour",
            "For each vehicle on the road.", page=ADVANCED),
    Setting("stop_cost", "Looking after each stop", COSTS, PLAN, 0, 0, 500, 1, "€ a day",
            "Cleaning, shelters and signs.", page=ADVANCED),
    Setting("overheads", "Offices and everything else", COSTS, PLAN, 0, 0, 1_000_000, 50, "€ a day"),
    Setting("shortest_break", "Break at the end of the line", COSTS, PLAN, guess.SHORTEST_BREAK_MIN, 0, 30, 1, "minutes",
            "The shortest it can be. Longer breaks need more vehicles."),
    Setting("break_share", "Break for the length of the journey", COSTS, PLAN, guess.BREAK_SHARE, 0, 50, 1, "% of it",
            "Used when it is longer than the shortest break."),

    Setting("street_track_price", "Track along a street", BUILDING, PLACE, guess.STREET_TRACK_PRICE, 0, 5000, 1, "€ million a km",
            "Both directions, with moving the pipes and cables underneath.", page=ADVANCED),
    Setting("track_price", "Track in the open", BUILDING, PLACE, guess.TRACK_PRICE, 0, 5000, 1, "€ million a km", page=ADVANCED),
    Setting("tunnel_price", "Track in a tunnel", BUILDING, PLACE, guess.TUNNEL_PRICE, 0, 5000, 5, "€ million a km", page=ADVANCED),
    Setting("station_price", "Station above ground", BUILDING, PLACE, guess.STATION_PRICE, 0, 5000, 0.5, "€ million", page=ADVANCED),
    Setting("underground_station_price", "Underground station", BUILDING, PLACE, guess.UNDERGROUND_STATION_PRICE, 0, 5000, 5, "€ million",
            "When every track at it is in a tunnel.", page=ADVANCED),

    Setting("fuss", "Willing to use public transport", WILLING, PLACE, guess.TRANSIT_FEELS_MIN, 0, 60, 1, "minutes",
            choices=((guess.TRANSIT_FEELS_MIN + 8, "Less"), (guess.TRANSIT_FEELS_MIN, "Usual"),
                     (guess.TRANSIT_FEELS_MIN - 8, "More")), fitted=True, page=EVERYDAY),
    Setting("value_of_time", "An hour is worth", WILLING, PLACE, guess.VALUE_OF_TIME, 1, 100, 0.5, "€",
            "Lower means that people care more about prices.", fitted=True),
    Setting("walking_feels", "A minute of walking feels like", WILLING, PLACE, guess.WALKING_FEELS, 0.5, 5, 0.1, "min riding", fitted=True),
    Setting("waiting_feels", "A minute of waiting feels like", WILLING, PLACE, guess.WAITING_FEELS, 0.5, 5, 0.1, "min riding", fitted=True),
    Setting("boarding_feels", "Each vehicle caught feels like", WILLING, PLACE, guess.BOARDING_FEELS_MIN, 0, 30, 1, "extra min",
            "So every change adds this again.", fitted=True),
    Setting("most_vehicles", "Most vehicles in one journey", WILLING, PLACE, guess.MOST_VEHICLES, 1, 3, 1, "",
            choices=((1, "1, no changes"), (2, "2"), (3, "3")), fitted=True),
    Setting("longest_walk", "Longest walk to a stop", WILLING, PLACE, guess.LONGEST_WALK_MIN, 1, 40, 1, "minutes", fitted=True),
    Setting("longest_change", "Longest walk to change", WILLING, PLACE, guess.LONGEST_CHANGE_MIN, 0, 20, 1, "minutes", fitted=True),
    Setting("longest_wait", "Average wait on infrequent routes", WILLING, PLACE, guess.LONGEST_WAIT_MIN, 1, 60, 1, "minutes",
            "People look up the time first, so they never wait much longer than this on average.", fitted=True),
    Setting("walking_kph", "Walking speed", WILLING, PLACE, guess.WALKING_KPH, 1, 10, 0.1, "km/h", fitted=True),
    Setting("easy_walk", "An easy walk to a stop", WILLING, PLACE, guess.EASY_WALK_MIN, 1, 30, 1, "minutes",
            "Only used to report who has a stop close by."),
    Setting("sensitivity", "How firmly people pick the best option", WILLING, PLACE, guess.SENSITIVITY, 0, 0.5, 0.005, "",
            "At 0 they choose at random.", fitted=True),

    Setting("travel", "How much people go out", DEMAND, PLACE, 100, 0, 500, 5, "% of usual",
            "Changes every kind of trip together.", page=EVERYDAY),
    Setting("people_per_home", "People in each home", DEMAND, PLACE, guess.PEOPLE_PER_HOME, 1, 8, 0.01, ""),
    Setting("homes_occupied", "Homes with somebody living in them", DEMAND, PLACE, guess.HOMES_OCCUPIED, 1, 100, 1, "%"),
    *(Setting(f"travel_{purpose.id}", f"Trips for {word}", DEMAND, PLACE, 100, 0, 500, 5, "% of usual")
      for purpose, word in zip(WEEKDAY.purposes, ("work", "school and college", "shopping", "leisure", "health", "visiting"))),

    Setting("traffic", "Traffic", DRIVING, PLACE, 1.0, 0.3, 1.5, 0.05,
            choices=((1.15, "Light"), (1.0, "Normal"), (0.75, "Heavy")),
            hint="Heavy traffic slows cars and buses by a quarter.", page=EVERYDAY),
    Setting("can_drive", "Could go by car if they wanted", DRIVING, PLACE, guess.CAN_DRIVE, 0, 100, 1, "%"),
    Setting("car_kph", "Average car speed", DRIVING, PLACE, guess.CAR_KPH, 5, 80, 1, "km/h",
            "In normal traffic, including junctions."),
    Setting("car_litres", "Fuel a car uses for 100 km", DRIVING, PLACE, guess.CAR_LITRES_PER_100KM, 0, 30, 0.5, "litres"),
    Setting("parking", "Parking and walking to the car", DRIVING, PLACE, guess.PARKING_FEELS_MIN, 0, 60, 1, "minutes",
            "Raise this for a city centre where parking is hard or expensive."),
    Setting("no_car", "Extra trouble without a car", DRIVING, PLACE, guess.NO_CAR_FEELS_MIN, 0, 90, 1, "minutes",
            "For a taxi, a bicycle or asking for a lift."),

    Setting("full_limit", "Give up after this many full vehicles", PATIENCE, PLACE, guess.MOST_FULL_VEHICLES, 1, 10, 1, ""),
    Setting("patience", "Give up after waiting", PATIENCE, PLACE, guess.MOST_PATIENCE_MIN, 5, 240, 5, "minutes"),
    Setting("boarding_seconds", "Time for each person to board", PATIENCE, PLACE, guess.BOARDING_SECONDS, 0, 30, 0.5, "seconds",
            "After the first five. Crowds make vehicles late."),
]
BY_ID = {setting.id: setting for setting in SETTINGS}


def make_rules(place: dict | None = None, plan: dict | None = None) -> SimpleNamespace:
    """All the settings together: rules.fare, rules.traffic and so on.

    `place` and `plan` only hold the numbers that somebody has changed.
    """
    return SimpleNamespace(**{**{setting.id: setting.default for setting in SETTINGS}, **(place or {}), **(plan or {})})


def find_mistake(values: dict, belongs_to: str) -> str | None:
    """A reason these values can't be used, or None if they are fine."""
    for name, value in values.items():
        setting = BY_ID.get(name)
        if not setting or setting.belongs_to != belongs_to:
            return f"There is no setting called {name}."
        if not is_number(value) or not setting.least <= value <= setting.most:
            return f"{setting.label} must be from {setting.least:g} to {setting.most:g}."
    return None


def without_defaults(values: dict) -> dict:
    """Only keep what was changed, so that better defaults later still reach everyone."""
    return {name: value for name, value in values.items() if value != BY_ID[name].default}


def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
