"""Who takes public transport to an event, and when.

People come from three places:
  home              residents, spread over the town in the same way as everybody else
  the station       people from outside who come by train
  park and ride     people from outside who leave their cars somewhere and need a bus

Anyone else from outside drives all the way, so they never use the network. The rest choose
in the same way as for any other trip (choices.py), except that parking near the event is
harder than usual, and people at a park and ride can only walk or catch something.
"""
from types import SimpleNamespace

import numpy as np

from transit import assumptions as guess
from transit.calendar import Event
from transit.choices import as_minutes, share_of_first, share_using_transit, walking_time
from transit.geometry import to_metres
from transit.journeys import metres_per_min

MOST_ARRIVE = 0.65      # how far through the arriving time the busiest moment is
MOST_LEAVE = 0.2        # and through the leaving time


class EventTravel:
    def __init__(self, event: Event, plan):
        self.event, self.plan = event, plan
        forecast, centre = plan.forecast, (plan.pathfinders.location.lat, plan.pathfinders.location.lon)
        self.venue = np.array(to_metres((event.place.lat, event.place.lon), centre))
        stops = forecast.positions
        zones = forecast.demand.people.zones

        positions, people, can_drive, from_parking = [], [], [], []

        def add(point, number, drives, parked=False):
            if number > 0:
                positions.append(point)
                people.append(number)
                can_drive.append(drives)
                from_parking.append(parked)

        residents = sum(zone.residents for zone in zones)
        stations = [zone for zone in zones if zone.is_station]
        for zone in zones:
            if zone.residents > 0:
                add(to_metres((zone.lat, zone.lon), centre), event.locals * zone.residents / residents, plan.rules.can_drive / 100)
        for zone in stations:
            add(to_metres((zone.lat, zone.lon), centre), event.outside * event.by_train / 100 / len(stations), 0)
        if event.park_and_ride:
            add(to_metres((event.park_and_ride.lat, event.park_and_ride.lon), centre), event.outside * event.by_park_and_ride / 100, 0, True)
        elif len(stops):
            furthest = stops[np.linalg.norm(stops - self.venue, axis=1).argmax()]
            add(furthest, event.outside * event.by_park_and_ride / 100, 0, True)

        self.positions = np.array(positions, dtype=float).reshape(-1, 2)
        self.people, self.can_drive = np.array(people), np.array(can_drive)
        self.from_parking = np.array(from_parking, dtype=bool)
        self.distances = np.linalg.norm(self.positions - self.venue, axis=1)
        # Minutes on foot between each stop and each group, and the event.
        self.walk = np.linalg.norm(self.positions[:, None] - stops[None], axis=2) / metres_per_min(plan.rules)
        self.venue_walk = np.linalg.norm(stops - self.venue, axis=1) / metres_per_min(plan.rules)
        self._routes = {}

    def setting_off(self, now: float, starts_at: float, going_home: bool):
        """The people who set off in the minute after `now`, both in seconds.

        `starts_at` is when the event starts on this occasion. Returns None if nothing runs,
        or (expected number, first stop, last stop, walk to the stop in seconds, fare), with
        an entry for each group.
        """
        event, routes = self.event, self._best_routes(int(now // 3600) % 24, going_home)
        if routes is None:
            return None
        share, first, last, walk, minutes, fare = routes
        if going_home:
            ends_at = starts_at + (event.end - event.start) * 60
            timing = _spread(now, ends_at, event.leave_over * 60, MOST_LEAVE)
        else:
            # They leave in time to get there when they want to.
            timing = _spread(now + minutes * 60, starts_at - event.arrive_over * 60, event.arrive_over * 60, MOST_ARRIVE)
        return self.people * share * timing, first, last, walk * 60, fare

    def _best_routes(self, hour: int, going_home: bool):
        if (hour, going_home) not in self._routes:
            self._routes[hour, going_home] = self._find_routes(hour, going_home)
        return self._routes[hour, going_home]

    def _find_routes(self, hour: int, going_home: bool):
        choices = self.plan.choices(hour)
        if not choices or not len(self.people):
            return None
        rules, count = self.plan.rules, np.arange(len(self.people))
        time = choices.journeys.time.T if going_home else choices.journeys.time     # [their stop, stop by the event]

        def feels(walk):
            return np.where(walk <= rules.longest_walk, walk * rules.walking_feels, np.inf)
        # The best stop by the event for each of their stops, and then the best of theirs.
        by_event = time + feels(self.venue_walk)[None, :]
        nearest = by_event.argmin(axis=1)
        total = feels(self.walk) + by_event[np.arange(len(nearest)), nearest][None, :]
        theirs = total.argmin(axis=1)
        felt, near_event = total[count, theirs], nearest[theirs]

        fare = rules.fare * (rules.peak_fare / 100 if hour in guess.PEAK_HOURS else 1)
        crowded = SimpleNamespace(**{**vars(rules), "parking": rules.parking + self.event.parking})
        share = share_using_transit(felt, self.distances, self.can_drive, fare, crowded)
        on_foot = share_of_first(rules.sensitivity, felt + as_minutes(fare, rules), walking_time(self.distances, rules))
        share = np.where(self.from_parking, on_foot, share)
        # Felt time counts walking and waiting for more than they are, so this is about right.
        minutes = np.where(np.isfinite(felt), felt * 0.7, 0)
        if going_home:
            return share, near_event, theirs, self.venue_walk[near_event], minutes, fare
        return share, theirs, near_event, self.walk[count, theirs], minutes, fare


def _spread(time, start: float, length: float, peak: float):
    """The share of people in the minute after `time`, rising steadily to a peak and then falling."""
    def so_far(moment):
        x = np.clip((moment - start) / length, 0, 1)
        return np.where(x < peak, x * x / peak, 1 - (1 - x) ** 2 / (1 - peak))
    return so_far(np.asarray(time) + 60) - so_far(np.asarray(time))
