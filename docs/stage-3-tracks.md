# How trams and trains work

Buses use the roads that are already there. Trams and trains need tracks, which you build.

## Building a line

1. Press **Edit**, then **Tracks**.
2. **Double-click** the map to add a station. Double-clicking a bus stop makes it a station too, so people can change there.
3. **Click one station after another** to lay track between them.
4. Choose what kind of track it is, in the bar at the bottom for new track, or on its card once it is laid:

| Kind | Where it goes | Tram | Overground | Underground |
|---|---|---|---|---|
| Street | Always follows the roads | Yes | Yes | Yes |
| Open | Over fields, and anywhere without a building | | Yes | Yes |
| Tunnel | Under anything | | | Yes |

5. **Drag a track** to send it another way, as many times as you like. Each drag adds a dot. Drag a dot to move it, or click it to take it out. Street track goes along other streets. The other two curve.
6. Press **Done**, then **New route**, and choose a tram or train. Click the stations it should stop at.

Any number of lines can share a track, and a line can run through a station without stopping. A track in red can't be used yet. Click it to see why.

## What it costs

Building is paid for once, and shown apart from the daily costs under **Results**. The prices are under **Settings > Advanced > Building costs**:

| | Starting price |
|---|---|
| Track along a street | €30 million a km |
| Track in the open | €20 million a km |
| Tunnel | €110 million a km |
| Station above ground | €2 million |
| Underground station | €80 million |

These are rough guesses. Real projects are usually reported as one price for each kilometre, with the stations included. The Eno Center for Transportation found that mostly underground lines outside the US average [about $215 million a km](https://ggwash.org/view/amp/80007). A tunnel with a station every kilometre or so comes to about the same here.

## The path through the code

    transit/modes.py          which kinds of track a tram or a train can use
    transit/network.py        Track, and stops that are stations
        │
    transit/tracks.py         the shape of a track, what is in its way, the way along it, and its price
        │
    transit/lines.py          uses it for a route, in place of the roads
        │
    tracks.js                 laying it on the page
    train-shape.js, train-model.js      the carriages

`TrackPaths` has the same methods as `RoadPaths`. That is why timetables, passengers and the live world needed almost no changes: they never ask whether something runs on roads or rails.

## The ideas worth understanding

### 1. Curves through points

An open track or a tunnel has to pass through every dot without a corner. `curve` uses a **centripetal Catmull-Rom spline**. Between each two dots it draws a cubic, whose direction at a dot depends on the dots on either side. Two neighbouring cubics use the same dots to decide it, so they meet smoothly.

"Centripetal" means that the parameter grows with the square root of the distance between dots. With equal steps instead, the curve can make a loop when two dots are close together.

### 2. Is there a building in the way?

Kilkenny has more than 13,000 buildings. Checking each one against a track would be slow, so they are kept in an **R-tree**: boxes inside larger boxes. If a track misses a large box, it misses everything in it.

A street track is checked too, but as a thinner line. Maps are rarely exact to the metre, and some streets are narrow.

### 3. Speeding up and slowing down

Trains gain and lose about 1 metre per second each second. Reaching a speed v and stopping again covers v² / a metres, so between stations d metres apart

    time = d / v + v / a        if d is at least v² / a
    time = 2 √(d / a)           if it isn't, because the train never reaches full speed

That is why stations close together make a line slow, however fast the train is. Along a street, the speed limit is 50 km/h.

### 4. Doors

A bus lets people on one at a time. A train has many doors, so a crowd divides by the number of doors before it makes the train late. You can change the number in the Garage.

### 5. Trains that bend

A carriage is a straight model, but a train follows a curve. So each carriage is placed separately, a fixed distance behind the one in front, measured along the track.

## Things it doesn't do yet

- Trains don't get in each other's way, so two can be in the same place on a shared track.
- Any sharp turn is allowed, although real trains need wide curves.
- Tracks only join at stations.
- Track costs nothing to look after once it is built.
- Trains are drawn with fewer carriages than real ones.

## Check your understanding

1. Two stations are 400 m apart. With a = 1, what is the fastest speed that is any use? What is it for 100 m?
2. Why do two neighbouring cubics in `curve` have the same direction where they meet?
3. In `for_mode`, what would go wrong if every kind of transport used the same list of tracks?
4. Lay the same line in the open and in a tunnel. How many passengers a day would make the tunnel worth its price, and over how many years?
5. Set the number of doors on a train to 1 and hold a match at Nowlan Park. What happens, and why does it get worse along the line?
