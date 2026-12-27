# How the live world works

The world has a clock that keeps running, from day 1 to day 2 and on. Buses move, people turn up at stops, and money comes in and goes out. You can change anything while it runs.

## Using it

| Control | What it does |
|---|---|
| Pause / Play, or the space bar | Stops and starts the clock |
| 1×, 15×, 60×, 300× | How many seconds pass in the world for each real one |
| Skip an hour | Jumps ahead |

- **Click a bus** to see how full and how late it is, and to follow it.
- **Zoom in** to see more: dots, then pictures with the number on board, then buses from above and people at the stops.
- **Colours show who wants what.** People waiting are drawn in the colour of the route they need. Two colours mean either will do. Click a stop to see where they are going and what leaves next.
- **A red ring** marks a stop where somebody couldn't get on in the last 20 minutes.
- **Results** lists each day so far, above the forecast for a typical one.

It runs in Edit mode too. Buses already out finish their round trip on the old route, and the next departure uses the new one. The clock stops while the browser tab is hidden. Your day, time and totals are saved every hour of world time.

## The path through the code

    transit/passengers.py       the forecast: who would like to travel in each hour
        │
    transit/live_plan.py        one version of the network: when buses leave, and which suit whom
        │
    transit/world.py            the clock, the buses, the passengers and the money
        │
    transit/world_report.py     describes what happened
        │
    web/worlds.py               keeps the running worlds, and notices edits
        │
    live.js, live-map.js        play it back and draw it

## The ideas worth understanding

### 1. Jumping between events

A simple simulation moves everything forward a little, again and again. Most of that work is wasted, because most of the time nothing happens to a bus except that it keeps driving.

This one keeps a list of things that will happen, in order of time. It takes the first, sets the clock to that moment, and deals with it. That usually adds another: a bus leaving one stop adds "arrives at the next stop at 08:14:32". This is called **discrete-event simulation**. The list is a heap, the same structure used to find routes in stage 3a.

It also means the speed makes no difference to the result. `test_it_doesnt_matter_how_often_the_page_asks` checks that.

### 2. Random arrivals

The forecast might say that 90 people an hour want to go from A to B. They don't arrive exactly 40 seconds apart. The number in each minute follows a **Poisson distribution**, which describes events that happen independently at a steady average rate. So every day is a little different.

If the next bus is more than 20 minutes away, people look up the time and arrive shortly before it.

### 3. Being late

- A bus never leaves a stop early.
- It drives past a stop if nobody wants to get on or off, unless it is early.
- The usual stopping time is enough for 5 people. Each one after that takes 2.5 seconds.
- A late bus cuts its break to as little as a minute.
- If no bus is back in time for a departure, it leaves late. If the next departure comes round first, the earlier one is cancelled.

So a crowd makes a bus late, a late bus finds a bigger crowd at the next stop, and it gets later still. That is why real buses bunch together.

### 4. Full buses

People board in the order they arrived. Everyone has a destination, and only gets on a bus that helps them reach it. At a shared stop, that may be one route or several. If several will do, they take whichever comes first, unless it is so slow that waiting is better.

Someone who can't get on waits for the next one, and gives up after two full buses, or after 90 minutes. Both can be changed in the settings.

### The end of the line

At the end of the line, everybody gets off. The bus takes its break, then leaves with the next departure. If the timetable needs fewer buses by then, it goes home.

A loop has no end, so people going past its first stop stay in their seats during the break and carry on. The forecast counts that wait too, so a long break makes the loop less attractive. They only have to get off if their bus goes home, if another one leaves first, or if you change the route. They then wait for the next one, without paying again.

### 5. A film, a few seconds ahead

Python works out what happens and the page draws it. Asking Python where everything is 60 times a second would be too slow. Instead, the page asks for the next few seconds as a list: "bus 4 leaves at this time, arrives at that time, along this road". It can then work out every position in between.

An edit shows up after about 3 seconds, because that much has already been filmed.

Everything is worked out whether or not you can see it. Zooming only changes how much is **drawn**. If people off the screen weren't simulated, the results would depend on where you were looking.

## Checking it

Averaged over several days, the world should agree with the forecast, which is worked out in a completely different way. With Kilkenny's two real routes every 30 minutes:

| For one day | Forecast | Six live days |
|---|---|---|
| Journeys | 1,156 | 1,077 to 1,178 |
| Average wait | 9.8 min | 9.4 to 9.8 min |
| Running cost | €6,222 | €6,222 on all full days |

This check found a mistake in the forecast. People who got off one stop early and walked the rest were counted as catching another bus.

## Things it doesn't do yet

- The forecast in **Results** is always for a typical weekday. The live days follow the [calendar](stage-3-events.md).
- People don't change their minds after a bad experience. Leaving them behind every morning doesn't lower tomorrow's demand.
- Traffic is the same all day, and buses don't get in each other's way.

## Check your understanding

1. Why does `_add` store a counter as well as the time?
2. In `next_departure`, why start looking from the day before?
3. Two buses run every 10 minutes, and one is 5 minutes late. Which has more people waiting for it? What happens to the bus behind?
4. What would go wrong if `_people_set_off` always added exactly the average number of people?
5. `change_plan` doesn't touch the buses that are out. Where is it decided whether they can be used again?
