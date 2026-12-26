"""How people choose between walking, public transport and other ways to travel.

Each option is scored by how many minutes it feels like. The chance of choosing one is

    e^(-k × its time) / the sum of e^(-k × time) for every option

This is a "logit" model. The best option is the most popular, but not everybody picks it,
because people differ in ways that we can't see. The number k is SENSITIVITY.
"""
import numpy as np

from transit import assumptions as guess


def walking_time(distances: np.ndarray) -> np.ndarray:
    """How long it feels to walk the whole way."""
    return distances * guess.DETOUR / (guess.WALKING_KPH * 1000 / 60) * guess.WALKING_FEELS


def driving_time(distances: np.ndarray) -> np.ndarray:
    return distances * guess.DETOUR / (guess.CAR_KPH * 1000 / 60) + guess.PARKING_FEELS_MIN


def share_using_transit(transit: np.ndarray, distances: np.ndarray, can_drive: np.ndarray) -> np.ndarray:
    """The share of people who choose public transport, between every pair of zones.

    `can_drive` is the share who could go by car, for each pair. The rest can still
    find another way, such as a taxi or a bicycle, but it is less convenient.
    """
    walking, driving = walking_time(distances), driving_time(distances)
    transit = transit + guess.TRANSIT_FEELS_MIN
    with_car = _share_of_first(transit, walking, driving)
    without_car = _share_of_first(transit, walking, driving + guess.NO_CAR_FEELS_MIN)
    return can_drive * with_car + (1 - can_drive) * without_car


def _share_of_first(first: np.ndarray, *others: np.ndarray) -> np.ndarray:
    # Comparing with the first option avoids dividing two extremely small numbers.
    # If there is no journey, `first` is infinite and the share is 0.
    with np.errstate(over="ignore"):
        rivals = sum(np.exp(np.minimum(guess.SENSITIVITY * (first - other), 700)) for other in others)
    return np.where(np.isfinite(first), 1 / (1 + rivals), 0)
