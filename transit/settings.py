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

PLAN, PLACE = "plan", "place"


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
    advanced: bool = False
    fitted: bool = False            # chosen so that the model matches Kilkenny's real buses
    choices: tuple = ()             # (value, label) pairs to show as buttons, not a number


MONEY, PEOPLE, TRAFFIC = "Money", "People", "Traffic"

SETTINGS = [
    Setting("fare", "Ticket price", MONEY, PLAN, guess.FARE, 0, 20, 0.05, "€",
            "For a whole journey, including any changes."),
    Setting("fuel_price", "Fuel price", MONEY, PLACE, guess.FUEL_PRICE, 0, 10, 0.05, "€ a litre",
            "Affects your vehicles, and people who drive."),
    Setting("traffic", "Traffic", TRAFFIC, PLACE, 1.0, 0.3, 1.5, 0.05,
            choices=((1.15, "Light"), (1.0, "Normal"), (0.75, "Heavy")),
            hint="Heavy traffic slows cars and buses by a quarter."),
    Setting("fuss", "Willing to use public transport", PEOPLE, PLACE, guess.TRANSIT_FEELS_MIN, 0, 60, 1, "minutes",
            choices=((guess.TRANSIT_FEELS_MIN + 8, "Less"), (guess.TRANSIT_FEELS_MIN, "Usual"),
                     (guess.TRANSIT_FEELS_MIN - 8, "More")), fitted=True),
    Setting("can_drive", "Could go by car if they wanted", PEOPLE, PLACE, guess.CAN_DRIVE, 0, 100, 1, "%"),

    Setting("student_fare", "Pupil and student ticket", MONEY, PLAN, guess.STUDENT_FARE, 0, 100, 5, "% of full price", advanced=True),
    Setting("retired_fare", "Retired person's ticket", MONEY, PLAN, guess.RETIRED_FARE, 0, 100, 5, "% of full price", advanced=True),
    Setting("driver_cost", "Driver and staff", MONEY, PLAN, guess.DRIVER_COST, 0, 200, 1, "€ an hour",
            "For each vehicle on the road.", advanced=True),
    Setting("shortest_break", "Break at the end of the line", TRAFFIC, PLAN, 5, 0, 30, 1, "minutes",
            "Never less than 10% of the journey.", advanced=True),
    Setting("car_kph", "Average car speed", TRAFFIC, PLACE, guess.CAR_KPH, 5, 80, 1, "km/h",
            "In normal traffic, including junctions.", advanced=True),
    Setting("parking", "Parking and walking to the car", TRAFFIC, PLACE, guess.PARKING_FEELS_MIN, 0, 60, 1, "minutes",
            "Raise this for a city centre where parking is hard or expensive.", advanced=True),
    Setting("no_car", "Extra trouble without a car", PEOPLE, PLACE, guess.NO_CAR_FEELS_MIN, 0, 90, 1, "minutes",
            "For a taxi, a bicycle or asking for a lift.", advanced=True),
    Setting("people_per_home", "People in each home", PEOPLE, PLACE, guess.PEOPLE_PER_HOME, 1, 8, 0.01, "", advanced=True),
    Setting("walking_feels", "A minute of walking feels like", PEOPLE, PLACE, guess.WALKING_FEELS, 0.5, 5, 0.1, "minutes riding", advanced=True, fitted=True),
    Setting("waiting_feels", "A minute of waiting feels like", PEOPLE, PLACE, guess.WAITING_FEELS, 0.5, 5, 0.1, "minutes riding", advanced=True, fitted=True),
    Setting("boarding_feels", "Each vehicle caught feels like", PEOPLE, PLACE, guess.BOARDING_FEELS_MIN, 0, 30, 1, "extra minutes",
            "So every change adds this again.", advanced=True, fitted=True),
    Setting("longest_walk", "Longest walk to a stop", PEOPLE, PLACE, guess.LONGEST_WALK_MIN, 1, 40, 1, "minutes", advanced=True, fitted=True),
    Setting("value_of_time", "An hour is worth", PEOPLE, PLACE, guess.VALUE_OF_TIME, 1, 100, 0.5, "€",
            "Lower means that people care more about prices.", advanced=True, fitted=True),
    Setting("sensitivity", "How firmly people pick the best option", PEOPLE, PLACE, guess.SENSITIVITY, 0, 0.5, 0.005, "",
            "At 0 they choose at random.", advanced=True, fitted=True),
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
