"""Every rough guess about people and buildings, in one place.

These are the starting values. Those listed in settings.py can also be changed on the
Settings page. Replace the rest here as real figures become available. docs/stage-2-demand.md says where each one comes from.
"""
from transit.land_use import EDUCATION, HEALTH, INDUSTRY, LEISURE, OFFICE, SHOP, TRANSPORT

# ---------------------------------------------------------------- who lives here

PEOPLE_PER_HOME = 2.74
HOMES_OCCUPIED = 92             # percent; the rest are empty or holiday homes

# OpenStreetMap often draws a block of flats or a row of houses as one building.
LARGE_HOME_M2 = 300             # a home covering more ground than this is really several
LARGE_HOME_LEVELS = 2           # storeys to assume when they aren't recorded
FLOOR_PER_HOME_M2 = 110         # including walls, stairs and corridors

# The share of residents in each group. They must add up to 1.
WORKER, STUDENT, RETIRED, OTHER = "worker", "student", "retired", "other"
GROUP_SHARES = {WORKER: 0.45, STUDENT: 0.22, RETIRED: 0.13, OTHER: 0.20}
GROUP_LABELS = {
    WORKER: "Workers", STUDENT: "Pupils and students",
    RETIRED: "Retired people", OTHER: "Everyone else",
}

# ---------------------------------------------------------------- what buildings hold

# Floor area for each job. These are for whole buildings, so they allow for
# corridors, storage and empty units.
FLOOR_PER_JOB_M2 = {
    SHOP: 60, OFFICE: 30, INDUSTRY: 100, LEISURE: 60, HEALTH: 45, EDUCATION: 150, TRANSPORT: 200,
}
FLOOR_PER_STUDENT_M2 = 12

# Visits on a typical weekday for each square metre of floor.
VISITS_PER_M2 = {SHOP: 0.05, LEISURE: 0.08, HEALTH: 0.03}

# Floor area to assume when a place has no outline, such as a shop that is only a dot.
USUAL_FLOOR_M2 = {
    SHOP: 120, OFFICE: 150, INDUSTRY: 300, LEISURE: 150, HEALTH: 150, EDUCATION: 300, TRANSPORT: 200,
}
# Schools and colleges marked only by a dot or their grounds are bigger than a creche.
USUAL_FLOOR_BY_TAG_M2 = {
    "amenity=school": 3000, "amenity=college": 3000, "amenity=university": 10_000,
    "amenity=hospital": 10_000, "shop=supermarket": 1500, "shop=mall": 8000,
    "tourism=hotel": 2500, "leisure=stadium": 500, "leisure=park": 500,
}

# A business inside a larger building uses at most this many times its usual floor area.
# The rest keeps the building's own purpose.
MOST_TIMES_USUAL = 4

# ---------------------------------------------------------------- coming and going

# Even where there is work for everyone, some people work elsewhere and others
# travel in to take their place.
WORK_ELSEWHERE = 0.20
STUDY_ELSEWHERE = 0.10

# How many arrive by each kind of main road, compared with the others.
GATEWAY_WEIGHTS = {
    "motorway": 8, "trunk": 6, "primary": 5, "secondary": 3, "tertiary": 1.5, "train": 4,
}

# ---------------------------------------------------------------- choosing how to travel

# Out of 100 people, how many could go by car (driving or being driven) if they wanted.
CAN_DRIVE = 70

WALKING_KPH = 4.8
CAR_KPH = 25                    # average in a town, including junctions
DETOUR = 1.3                    # real streets are this much longer than a straight line

# How long a minute feels, compared with a minute sitting on a bus.
WALKING_FEELS = 1.5
WAITING_FEELS = 2.0

# Extra minutes that each choice feels like it costs, whatever the distance.
TRANSIT_FEELS_MIN = 19          # planning around a timetable, and the risk of delays
BOARDING_FEELS_MIN = 5          # for each vehicle, so every change adds this again
PARKING_FEELS_MIN = 6           # walking to and from the car, finding a space, and paying
NO_CAR_FEELS_MIN = 20           # for a taxi, a bicycle or asking for a lift

# How firmly people pick the quicker option. At 0 they choose at random. At 0.06, an
# option that feels 10 minutes quicker is chosen about 1.8 times as often.
# This and TRANSIT_FEELS_MIN were set by comparing with Kilkenny's real buses.
SENSITIVITY = 0.06

# ---------------------------------------------------------------- money, in euros

# Kilkenny's Leap card fares: transportforireland.ie/kilkenny-city-services
FARE = 1.50
STUDENT_FARE = 50               # percentage of the full fare
PEAK_HOURS = {7, 8, 16, 17}     # when a higher fare can be charged
RETIRED_FARE = 0                # they travel free in Ireland

BREAK_SHARE = 10                # a driver's rest at the end of the line, as % of the journey
SHORTEST_BREAK_MIN = 5
DRIVER_COST = 45                # for each hour a vehicle is on the road, with other staff
FUEL_PRICE = 1.70               # a litre
CAR_LITRES_PER_100KM = 7
POWER_PRICE = 0.20              # a kWh

# Building tracks, in millions of euros. Whole projects are usually reported as one price for each
# kilometre. Outside the US, underground lines average about $215 million a km with their stations
# (Eno Center for Transportation), which these add up to with a station roughly every kilometre.
STREET_TRACK_PRICE = 30         # a km
TRACK_PRICE = 20
TUNNEL_PRICE = 110
STATION_PRICE = 2
UNDERGROUND_STATION_PRICE = 80

# What people would pay to save an hour. It turns prices into minutes.
VALUE_OF_TIME = 10

# ---------------------------------------------------------------- how far people will go

LONGEST_WALK_MIN = 12           # to a stop, or from one
LONGEST_CHANGE_MIN = 5          # walking between two stops to change
LONGEST_WAIT_MIN = 10           # on infrequent routes, people look up the time first
MOST_VEHICLES = 3               # how many people are willing to use in one journey
EASY_WALK_MIN = 5               # what counts as being close to a stop

# ---------------------------------------------------------------- patience, in the live world

MOST_FULL_VEHICLES = 2          # people give up after this many were too full for them
MOST_PATIENCE_MIN = 90          # and after waiting this long
BOARDING_SECONDS = 2.5          # for each person after the first few
