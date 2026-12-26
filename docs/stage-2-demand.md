# How stage 2 works

Stage 2 answers one question: on a typical weekday, how many people want to go from here to there, and when? That is the **demand**. It counts every trip, however people travel. Stage 3 will work out how many of them your buses can win.

## The path through the code

    transit/location.py              homes, places and roads from stage 1
        │
    transit/population.py            how many people live and work in each place
    transit/zones.py                 divides the map into squares, and finds the gateways
        │
    transit/coming_and_going.py      how many people enter and leave the circle
        │
    transit/demand.py                links homes to destinations
        │
    transit/demand_report.py         tidies the answer for the page

Two files hold the inputs:

- `assumptions.py` has every rough number about people and buildings.
- `day_types.py` says what people do on a kind of day, and at what time.

A good reading order is those two, then `population.py`, `demand.py` and `coming_and_going.py`.

## The ideas worth understanding

### 1. How many people

Homes × share occupied × people per home. A home covering more than 300 m² is treated as several, because blocks of flats and rows of houses are often drawn as one building.

Places work the other way round, from floor area. An office of 3,000 m² with 30 m² for each job has 100 jobs. The same school can be mapped as grounds, as buildings and as a dot, so `_floor_areas` makes sure each square metre is counted once.

### 2. The gravity model

People go to places that are big and near. For someone in zone i, the pull of zone j is

    pull = Aⱼ × e^(−dᵢⱼ / D)

- Aⱼ is how much is there, such as the number of shop visits it can take
- dᵢⱼ is the distance between them
- D is the usual distance for that kind of trip: 1.5 km for shopping, 3 km for work

Each zone's people are then shared out in proportion to the pull, so the trips from i to j are

    Tᵢⱼ = Oᵢ × pullᵢⱼ / Σₖ pullᵢₖ

where Oᵢ is the number of people setting off. If two shops are the same size and one is D further away, it gets 1/e of the trips, or about 37%.

### 3. Filling places evenly

For shopping, that is the end of it: a busy shop can always take more. Work and school are different, as a school has a fixed number of places. So the totals must be right in both directions, for each row (people leaving a zone) and each column (people arriving). `gravity` scales the columns to fit, then the rows, then the columns again, and repeats. Each round gets closer to fitting both. This is called iterative proportional fitting, or the Furness method.

### 4. Coming and going

You can set these three numbers yourself under **Settings**.

| Slider | Estimate |
|---|---|
| Coming in to work or study | Jobs and school places here that residents don't fill |
| Visiting for the day | Visits the shops and leisure places could take, beyond those by residents |
| Residents leaving | Residents who work or study but have no place here |

Even in a balanced town, 20% of workers and 10% of students are assumed to go elsewhere, and others come in to replace them.

All three are percentages of the residents. Your own numbers are saved for each location and survive downloading it again.

People enter through **gateways**: main roads that cross the edge, and train stations. Bigger roads get a larger share.

### 5. Time of day

Each purpose has 24 shares for setting off and 24 for coming back, each adding up to 1. Multiplying them by the trips gives the bars on the page. At 8:00 homes empty into schools and offices, and after 15:00 it reverses.

## How close is it?

For the 3 km circle around Kilkenny it estimates about 30,500 residents. The 2022 census counted 27,184 in the city. The areas aren't identical, but it suggests the estimate is around 12% too high. There is no such check on the number of trips, so trust the pattern more than the totals.

The weakest parts are:
- **Visitors.** A map shows how many shops there are, not how popular they are.
- **Jobs.** Floor area is a poor guide in large, half-empty or automated buildings.
- **Undescribed buildings.** Grey buildings on the **Map** view count as empty.
- **Overnight visitors.** Everyone from outside arrives and leaves on the same day.

## Where the numbers come from

| Number | Source |
|---|---|
| 2.74 people per home | [Irish census 2022](https://www.cso.ie/en/releasesandpublications/ep/p-cpp3/censusofpopulation2022profile3-householdsfamiliesandchildcare/privatehouseholdsandlivingalone/) |
| 45% workers, 13% retired | [Irish census 2022](https://www.cso.ie/en/releasesandpublications/ep/p-cpsr/censusofpopulation2022-summaryresults/employmentoccupationindustryandcommuting): 2.3 million at work and nearly 658,000 retired, out of 5.15 million |
| Floor area for each job | Rounded up from published guides for whole buildings, such as [this Australian list](https://www.planningportal.nsw.gov.au/modules/custom/job_insight_tool/data/Guidances%20Sources%20and%20Notes%20for%202023%20CPAG%20Workspace%20Ratios.pdf) |
| How often people go out | Guesses, loosely guided by England's [National Travel Survey](https://www.gov.uk/government/statistics/national-travel-survey-2025/nts-2025-trips-by-purpose-age-mode-and-sex) |
| Everything else, including all the times of day | Guesses |

They suit Ireland best. Change `assumptions.py` for somewhere very different.

## Adding to it later

- **Real census figures.** `count_people(location, known_population=27184)` scales every neighbourhood to match a real total. An import would only need to call that.
- **Weekends, holidays and events.** Write another `DayType` in `day_types.py` and add it to `DAY_TYPES`. A match day could add a purpose with its own times. `work_out_demand` already accepts any day, and the page would need a way to choose one.

## Check your understanding

1. In the gravity model, what happens to shopping trips as D gets very large? What about very small?
2. On the page, compare **Arriving** at 08:00 and 17:00. Why do the circles move?
3. Set **Coming in to work or study** to 0%. Which gateway circles are left at 08:00, and who are they?
4. Why does `test_everyone_who_sets_off_arrives_and_comes_back` check every hour and every zone, and not just the total?
5. Write a `SATURDAY` day type with no school and half the work. Which lines of `demand.py` need to change?
