# How stage 3 works

This guide covers stops, routes and timetables. [Passengers](stage-3-passengers.md) and [settings](stage-3-settings.md) have their own guides.

## Drawing a network

1. Press **Edit**, then **New route**.
2. Click the map to place stops. The route follows the quickest roads between them.
3. Drag the route to send it another way. A dot marks where you dragged it; click the dot to undo that.
4. Click the route to add a stop part way along, or click the first stop and choose **Finish as a loop**.
5. Choose a vehicle, and either how many to use or how often they run. Press **Done**.
6. Click any stop on the route to rename it, remove it, or add another after it.

Each location can have several networks, called plans on the page. Click the green sign to see them. **Copy** one to try a different version and keep the original.

## Several kinds of bus, and different times

Press the button under **Buses and times**. A route has a list of **shifts**. Each is some vehicles of one type, and when they run. For example:

| Vehicle | How many | Every | First leaves | Last leaves |
|---|---|---|---|---|
| 55-seat bus | 3 | *22* | 06:00 | 23:00 |
| 20-seat bus | 2 | *33* | 07:00 | 09:30 |

- Type in either **How many** or **Every**, and the other is worked out. The one in italics follows from the other, so if you make the route longer, 3 buses stay 3 buses and run less often.
- **Add more buses** adds a row. The rows can overlap.
- **Split** divides a row's hours in two, so that you can use a different number in each half.

For 3 buses on a round trip of 65 minutes, one can leave every 65 ÷ 3 = 21.7 minutes. That is rounded **up** to 22, because rounding down would need a fourth bus.

Two buses leaving together are hardly better than one. So when shifts overlap, `_best_delay` in `lines.py` holds the extra buses back for a few minutes, until they leave in the gaps between the others.

In the code, a route that uses two types of vehicle becomes two **lines**. They share the route's name, stops and passengers, but each has its own speed, size and timetable. People waiting take whichever comes first.

## Loops both ways

Choose **Loop**, then **Add a reverse loop**. This makes a second route with the same stops in the opposite order, so that nobody has to ride most of the way round to go back one stop.

The two are partners: change the stops of either one and the other follows. Each has its own buses and times. **Unlink** separates them.

`match_partners` in `network.py` keeps them the same. It compares each of the pair with how it was before, to see which one was changed. Reversing a loop keeps its first stop first, so a, b, c, d becomes a, d, c, b. Doing it twice gives back the original.

## Shared stops

Stops belong to the network, not to a route. A route is only a list of stop ids, so any number of routes can use the same stop. That gives three useful behaviours:

- Clicking within 40 m of a stop uses that stop. It doesn't make a new one.
- Moving a stop moves it for every route.
- Dropping one stop onto another joins them, and all their routes meet there.

A shared stop has a larger circle. The two sides of a road count as one stop, and stops that no route uses are removed.

The grey dots are the stops that exist in real life. Click one to use it, and it brings its real name.

## The path through the code

    transit/modes.py             a kind of transport, such as a bus, and what it runs on
    transit/vehicles.py          the models of it in the garage: their size, speed and cost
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

1. Describe it in `modes.py`: what it `runs_on`, and whether traffic slows it down.
2. Add at least one model of it to `usual_garage` in `vehicles.py`: its size, speed and costs.
3. If it doesn't run on `"roads"`, write a class with the same methods as `RoadPaths` and add it to `PATHFINDERS` in `lines.py`. A tube could simply go straight between its stops.
4. Let the Garage add vehicles of that kind, in `web/static/js/garage.js`. Routes can then choose it like any other vehicle.

Stops, sharing, timetables and drawing already work with any mode. `test_a_new_mode_only_needs_a_description_and_a_pathfinder` adds a pretend tube line that shares a stop with a bus.

## Things it doesn't do yet

- Buses drive at 70% of the speed limit in normal traffic. That can be changed, but it is the same all day.
- It doesn't know about bus-only turns, low bridges or narrow streets.
- The last departure is when the last bus leaves the first stop. It still finishes its round trip.

## Check your understanding

1. Draw a route along a one-way street. Why are there arrows, and why do **There** and **Back** differ?
2. A round trip takes 31 minutes with a bus every 15. How many buses? What if you cut 2 minutes from it?
3. Why would Dijkstra's algorithm fail if a road could have a negative time?
4. In `move_stop`, why is `s != stops[i - 1]` needed after two stops are joined?
5. If a loop has n stops, how many stops further is the longest ride with one direction? And with both?
6. Change `SAME_STOP_M` to 150. What gets easier, and what gets worse?
