# How days and events work

The **Events** tab changes what happens on particular days, so you can see how a network copes. Day 1 is a Monday.

## Using it

**This week** shows today and the next six days. **Go to it** moves the clock to just before the first event of that day.

**An event** is something at one place that people travel to especially. Start from an example or press **New event**. Then choose where, when and how many people. **Start it now** sends the first people on their way at once.

**A special day** changes every trip on that day, such as a bank holiday. Each kind of trip is a percentage of a typical weekday.

**How they went** reports on each event: who came by public transport, where people were left behind, the longest queue, and how long the crowd took to clear.

Events belong to the location, not to a plan. That makes the test fair: put two plans through the same match and compare the reports.

## The path through the code

    transit/calendar.py        what kind of day it is, and what is on
        │
    transit/event_travel.py    who takes public transport to an event, and when
        │
    transit/live_plan.py       the usual trips on that day, less those drawn away
        │
    transit/world.py           sends everyone on their way, and keeps the report

## The ideas worth understanding

### 1. Days are percentages

A Saturday isn't worked out from nothing. It is the weekday with each kind of trip multiplied by a number: work 35%, school 0%, shopping 130%. At weekends the hours are later too.

These are rough guesses. They are in `usual_days`, and you can change them at the bottom of the tab.

### 2. Four kinds of people

| Who | How they travel |
|---|---|
| Residents | Choose between bus, walking and driving, like any other trip. Parking at the event feels 15 minutes worse, or whatever you set |
| From outside, by train | Start at the station with no car |
| From outside, by park and ride | Start at the car park, and can only walk or take a bus |
| From outside, driving all the way | Never use your network |

If you don't choose a park and ride, people park by the stop furthest from the event. It moves if you change your routes, so the test still works.

### 3. Diverted trips

Some residents who go to a match would have gone shopping instead. Those trips have to come out, or the town would have more people than it really does.

If D residents are diverted, 2D trips disappear, there and back. They come out of shopping and leisure during the hours of the event. If T trips would have been made then, the share that still happens is

    1 − 2D / T, but never less than 0

### 4. Arriving is spread out, leaving isn't

People arrive over an hour or more, and most of them about two thirds of the way through it. They leave almost together. That is why going home is nearly always the harder test.

Both follow a **triangular distribution**: the number rises steadily to a peak, then falls steadily. `_spread` uses its cumulative form, so the shares over all the minutes add up to exactly 1.

## An example

A match at Nowlan Park with 12,000 people, on Kilkenny's two real routes:

| | Every 30 min | Every 5 min |
|---|---|---|
| Came by bus | 442 | 1,417 |
| Went home by bus | 350 | 756 |
| Longest queue | 905 | 940 |
| Time to clear the crowd | 84 min | 39 min |

Even at every 5 minutes, thousands of times somebody couldn't fit on. One stop near the ground has to cope with everybody. Adding a shuttle between the car park and the ground every 3 minutes, and leaving the usual routes alone, brings 1,938 people by bus. It costs about €14,700 for the day, against €35,600 for running both routes every 5 minutes.

## Things it doesn't do yet

- Timetables are the same every day of the week. You can't yet put on extra buses only for a match.
- Traffic isn't affected by an event, or by snow.
- Everyone at an event pays the full fare.
- Two events at the same time each draw people away separately.

## Check your understanding

1. Why do diverted residents take away two trips each, not one?
2. Show that `so_far` in `_spread` is 0 at the start, `peak` at the peak and 1 at the end.
3. Hold a match that ends after the last bus. What does **Left with nothing running** count?
4. Why is a report kept in the plan's world, when the event belongs to the location?
5. Add a shuttle route from the car park to the ground. How many buses do you need to clear the crowd in 30 minutes?
