"""How people choose between walking, public transport and other ways to travel.

Each option is scored by how many minutes it feels like, and prices are turned into
minutes too. The chance of choosing one is

    e^(-k × its time) / the sum of e^(-k × time) for every option

This is a "logit" model. The best option is the most popular, but not everybody picks it,
because people differ in ways that we can't see. The number k is the `sensitivity` setting.
"""
import numpy as np

from transit import assumptions as guess
from transit.settings import make_rules


def as_minutes(euros, rules):
    """How many minutes of travelling a price feels like."""
    return euros / rules.value_of_time * 60


def walking_time(distances: np.ndarray, rules=make_rules()) -> np.ndarray:
    """How long it feels to walk the whole way."""
    return distances * guess.DETOUR / (guess.WALKING_KPH * 1000 / 60) * rules.walking_feels


def driving_time(distances: np.ndarray, rules=make_rules()) -> np.ndarray:
    km = distances * guess.DETOUR / 1000
    fuel = km * guess.CAR_LITRES_PER_100KM / 100 * rules.fuel_price
    return km / (rules.car_kph * rules.traffic) * 60 + rules.parking + as_minutes(fuel, rules)


def share_using_transit(transit: np.ndarray, distances: np.ndarray, can_drive: np.ndarray,
                        fare: float = guess.FARE, rules=make_rules()) -> np.ndarray:
    """The share of people who choose public transport, between every pair of zones.

    `can_drive` is the share who could go by car, for each pair. The rest can still
    find another way, such as a taxi or a bicycle, but it is less convenient.
    """
    walking, driving = walking_time(distances, rules), driving_time(distances, rules)
    transit = transit + rules.fuss + as_minutes(fare, rules)
    with_car = _share_of_first(rules.sensitivity, transit, walking, driving)
    without_car = _share_of_first(rules.sensitivity, transit, walking, driving + rules.no_car)
    return can_drive * with_car + (1 - can_drive) * without_car


def _share_of_first(sensitivity: float, first: np.ndarray, *others: np.ndarray) -> np.ndarray:
    # Comparing with the first option avoids dividing two extremely small numbers.
    # If there is no journey, `first` is infinite and the share is 0.
    reachable = np.isfinite(first)
    first = np.where(reachable, first, 0)
    rivals = sum(np.exp(np.minimum(sensitivity * (first - other), 700)) for other in others)
    return np.where(reachable, 1 / (1 + rivals), 0)
