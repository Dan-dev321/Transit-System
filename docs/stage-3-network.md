# How stage 3 works

Stage 3 comes in three parts. This guide covers **3a**: stops, routes and timetables. Passengers (3b) are in [their own guide](stage-3-passengers.md), and the live simulation (3c) comes next.

## Drawing a network

1. Open the **Routes** tab and press **New route**.
2. Click the map to place stops. The route follows the quickest roads between them.
3. Drag the route to send it another way. A dot marks where you dragged it; click the dot to undo that.
4. Click the route to add a stop part way along, or click the first stop again to make a loop.
5. Set the times and how often it runs, then press **Done**.

Each location can have several networks. **Copy** one to try a different version and keep the original.

## Shared stops

Stops belong to the network, not to a route. A route is only a list of stop ids, so any number of routes can use the same stop. That gives three useful behaviours:

- Clicking within 40 m of a stop uses that stop. It doesn't make a new one.
- Moving a stop moves it for every route.
- Dropping one stop onto another joins them, and all their routes meet there.

A shared stop has a larger circle. The two sides of a road count as one stop, and stops that no route uses are removed.

The grey dots are the stops that exist in real life. Click one to use it, and it brings its real name.

## The path through the code

    transit/modes.py             what a bus is: its speed, size and what it runs on
    transit/network.py           stops, routes, and the rules for sharing stops
        │
    transit/lines.py             finds the way along each route, and its timetable
        └── transit/road_paths.py     the search for the quickest way along the roads
        │
    transit/network_report.py    tidies the answer for the page

A good reading order is `modes.py`, `network.py`, `lines.py`, then `road_paths.py`.

## The ideas worth understanding

### 1. Dijkstra's algorithm

The roads are a directed graph, and each road's weight is the time to drive it. To find the quickest way from A to B:

1. Note that A can be reached in 0 seconds, and nothing else can be reached yet.
2. Take the junction with the smallest time that hasn't been finished.
3. For each road out of it, see if that gives a quicker time to the junction at the other end.
4. Repeat until B is finished.

It works because no weight is negative. When a junction has the smallest time of all those left, any other way to it would have to pass through somewhere further away. A **heap** makes finding the smallest one fast.

Real stops are part way along a road, so the search starts and ends in the middle of roads and not only at junctions.

### 2. There and back are different

One-way streets mean the way back has to be searched for separately. In a test of 200 random Kilkenny journeys, about 30% differed by more than 5% between the two directions.

Buses also can't easily turn round in the road, so doing that counts as 120 extra seconds during the search. Often it is then better to go round the block.

### 3. How many vehicles?

    vehicles = round trip time ÷ minutes between departures, rounded up

If a round trip takes 50 minutes and a bus leaves every 15, you need 50 ÷ 15 = 3.33, so 4 buses. The round trip includes a break at each end of at least 5 minutes, or 10% of the journey.

This is why running a route twice as often costs about twice as much, and why shortening a route slightly can sometimes save a whole bus.

## Adding trams, a tube or an overground

1. Describe it in `modes.py`: its speed, capacity and what it `runs_on`.
2. If that isn't `"roads"`, write a class with the same methods as `RoadPaths` and add it to `PATHFINDERS` in `lines.py`. A tube could simply go straight between its stops.
3. Add a choice of mode to the route editor in `web/static/js/network.js`.

Stops, sharing, timetables and drawing already work with any mode. `test_a_new_mode_only_needs_a_description_and_a_pathfinder` adds a pretend tube line that shares a stop with a bus.

## Things it doesn't do yet

- Buses drive at 70% of the speed limit all day, with no rush hour.
- A route runs equally often all day.
- It doesn't know about bus-only turns, low bridges or narrow streets.
- The last departure is when the last bus leaves the first stop. It still finishes its round trip.

## Check your understanding

1. Draw a route along a one-way street. Why are there arrows, and why do **There** and **Back** differ?
2. A round trip takes 31 minutes with a bus every 15. How many buses? What if you cut 2 minutes from it?
3. Why would Dijkstra's algorithm fail if a road could have a negative time?
4. In `move_stop`, why is `s != stops[i - 1]` needed after two stops are joined?
5. Change `SAME_STOP_M` to 150. What gets easier, and what gets worse?
