"""Every rough guess about people and buildings, in one place.

Change the numbers here to suit another country, or replace them as real figures
become available. docs/stage-2-demand.md says where each one comes from.
"""
from transit.land_use import EDUCATION, HEALTH, INDUSTRY, LEISURE, OFFICE, SHOP, TRANSPORT

# ---------------------------------------------------------------- who lives here

PEOPLE_PER_HOME = 2.74
HOMES_OCCUPIED = 0.92           # the rest are empty or holiday homes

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
