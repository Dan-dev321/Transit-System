# How passengers work

Stage 2 worked out every trip people want to make. This part works out how many of them would use your network, which buses they'd catch, and who is left out.

## Using it

Click a route to see its main figures, how full it gets through the day (as a percentage, because its buses can be different sizes), and **All the figures** for the detail. The chart symbol at the top opens the results for the whole network.

| Button | What the map shows |
|---|---|
| Routes | Your lines and stops |
| Walking | How far each neighbourhood is from its nearest stop |
| Passengers | How many people travel along each road, and where they get on |

Click a route to see its own passengers, how full it gets and what it costs.

## The path through the code

    transit/journeys.py             the best way between any two stops, and who is on each bus
    transit/choices.py              how people choose between walking, the bus and a car
        │
    transit/passengers.py           puts it together for every hour of the day
        │
    transit/passengers_report.py    tidies the answer for the page

Most of the numbers can be changed in the app, under **Settings**. Their starting values are in `assumptions.py`.

## The ideas worth understanding

### 1. Time as it feels

Ten minutes at a bus stop feels longer than ten minutes on a bus. So every journey is scored in minutes *as they feel*:

    1.5 × walking + 2 × waiting + riding + 5 for each bus + 19 for using public transport at all + the fare

The 19 covers planning around a timetable and the risk of delays. The fare is turned into minutes using what an hour is worth to people. At €10 an hour, a €1.50 ticket feels like 9 minutes. Pupils pay half and retired people travel free, so the same bus feels quicker to them.

Driving is scored in the same way: the drive itself, parking, and the fuel.

### 2. Which bus to catch

If buses come every 10 minutes and you turn up at random, you wait 5 minutes on average. If two routes both go your way, you take whichever comes first and wait half as long.

But should you take a slower bus if it comes first? `_choose_routes` starts with the best route and adds the next best for as long as that lowers the average time. If route i runs fᵢ times a minute and takes tᵢ minutes, then with the routes in use:

    average time = (1 + Σ fᵢtᵢ) / Σ fᵢ

The 1 comes from the waiting: half a gap, felt twice. Adding a route helps exactly when its time is below the current average. This is called *optimal strategies*, from a 1989 paper by Spiess and Florian.

Changes are handled by working backwards. First find the best journeys with one bus. Then, for two buses, any stop where you can start a one-bus journey is a useful place to get off. Up to three are allowed.

### 3. Choosing whether to use it

If the options feel like t₁, t₂ and t₃ minutes, the share choosing the first is

    e^(−k·t₁) / (e^(−k·t₁) + e^(−k·t₂) + e^(−k·t₃))

This is a **logit** model. It is also what logistic regression uses. Only the differences between times matter, which you can check by adding the same number to all three.

Some people can't drive, so their alternative is a taxi, a bicycle or a lift, which feels 20 minutes worse. A setting says how many can.

### 4. Who can't be won over

People who arrive by road are already in a vehicle, so they aren't counted as possible passengers. People arriving at a train station are, because they have no car with them.

## Checking it against real life

This is the first part of the project that could be compared with real passengers. Kilkenny has two city routes, KK1 and KK2, which run [every 30 minutes](https://www.transportforireland.ie/getting-around/by-bus/kilkenny-city-services/) and carried [more than 404,000 people in 2024](https://www.nationaltransport.ie/news/kilkenny-city-bus-network-expands-with-more-than-12-per-cent-service-level-increase/). That is roughly 1,200 on a weekday.

I rebuilt both routes from their stops, used [the real fares](https://www.transportforireland.ie/kilkenny-city-services/), and adjusted two numbers, `TRANSIT_FEELS_MIN` and `SENSITIVITY`, until:

- the model gave a similar number: about 1,180 boardings
- doubling the frequency gave about 37% more passengers, which seemed realistic

With those numbers, doubling the fare loses about 30% of the passengers. That wasn't fitted to anything.

**Be careful what this proves.** The model matches because it was fitted to match. It hasn't been tested on a second town, and the order of the stops was my best guess. It should be good at comparing one Kilkenny plan with another. It is much less certain elsewhere, especially in a big city where driving is slow and parking is expensive.

**Costs are rough guesses, and probably too high.** The model says the two routes cost about €6,200 a day. The [first three-year contract](https://www.rte.ie/news/leinster/2020/0120/1109672-bus-routes) was €3.4 million, which is about €3,100 a day at 2020 prices. If you want to match that, lower **Driver and staff** in the advanced settings.

## Things it doesn't do yet

- This is a forecast of an average day, where everyone fits on. The [live world](stage-3-live-world.md) uses it to decide who turns up, and does leave people behind.
- Each trip is chosen on its own. Somebody whose last bus home is too early may still take the bus in the morning.
- Buses always turn up on time, and traffic is the same all day.
- Everyone in a 250 m square starts from the same point, though the **Walking** map uses each neighbourhood's own position.
- Everybody values an hour the same, whatever they earn.

## Check your understanding

1. Two routes serve your stop. Each runs every 10 minutes, and they take 10 and 18 minutes. Use the formula to decide whether to catch the slower one if it comes first.
2. Show that adding 5 minutes to every option leaves the logit shares unchanged.
3. Why does `test_nobody_is_lost_in_a_tangled_network` compare the total time felt with the time expected?
4. Copy your network and move half the buses from one route to another. Did the number of journeys go up or down, and why?
5. What happens to the shares as `SENSITIVITY` gets close to 0, or very large?
