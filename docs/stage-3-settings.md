# How the settings and screens work

## Settings

Press **Settings**. There are three pages.

| Page | What's on it |
|---|---|
| Custom | Ticket price, fuel, traffic, how willing people are to use buses, and visitors |
| Advanced | Reduced fares, driver costs, and how people feel about walking, waiting and changing |
| Garage | The vehicles routes can use: seats, speed, fuel and costs |

Anything you change is marked in yellow, with a **Reset** beside it.

### Two kinds of setting

Some numbers are decisions, such as the ticket price. Others are facts about a town, such as its traffic. The difference matters when you compare plans:

- **Decisions belong to a plan.** Copy a plan, raise the fare, and see which does better.
- **Facts belong to the location.** Both plans face the same traffic, so the comparison is fair.

The garage belongs to a plan too.

### The path through the code

    transit/assumptions.py      the starting values
        │
    transit/settings.py         the list of what can be changed, with limits and labels
    transit/vehicles.py         the same for vehicles
        │
    make_rules()                combines the place's changes with the plan's

`make_rules` returns one object, so the rest of the code just writes `rules.fare` or `rules.traffic`. Only changed numbers are saved. If a better default is found later, everyone who hadn't touched that setting gets it.

The page builds itself from the list in `settings.py`. To add a setting, add it there and use it: the page doesn't need changing.

### Be careful with the advanced page

The settings marked `fitted=True` were matched to Kilkenny's real buses. If you change one, a warning appears, because the passenger numbers no longer have anything real behind them.

## Watch and Edit

`web/static/js/` has one file for each part of the page.

| File | What it does |
|---|---|
| `screen.js` | Which mode, drawer and map view are showing |
| `plan.js` | The open network, and every change to it |
| `watch.js` | Watch mode |
| `editor.js` | Edit mode |
| `results.js`, `settings.js`, `garage.js`, `demand.js`, `buildings.js` | One drawer each |
| `locations.js`, `plan-list.js` | The drawer under the green sign |
| `network-map.js`, `results-map.js`, `demand-map.js`, `map.js` | Drawing on the map |

Two ideas keep these apart:

1. **One place for each kind of state.** Only `screen.js` knows what is open and only `plan.js` holds the network. Everything else asks them.
2. **Announcing changes.** `plan.js` doesn't know who shows the network. It calls everyone who asked to be told, using `onPlanChange`. A new part of the page can listen without changing `plan.js`.

Watch mode is safe because dragging is switched off in one place: `canDrag` in `main.js`.

## What comes next: a live world

The next part doesn't replay a finished day. It keeps a world with a clock that carries on from Monday to Tuesday and beyond:

- **A state**: the day and time, where each bus is, who is on it, who is waiting, and the money so far.
- **A step**: move everything forward by a few seconds.
- **Changes arrive between steps.** If you edit a route, buses already out finish their journey, and the new version starts from the next departure.

Sandbox mode and game mode can then share it. A game adds a budget and goals to the same world.

## Check your understanding

1. Should "the price of parking" belong to a plan or to a place? What if the council running the buses also sets it?
2. In `make_rules`, why does the order of the two sets of changes not matter?
3. Raise the fare from €1.50 in steps. Where is the income highest? Is that the best fare for the town?
4. Give a quiet route the 20-seat bus. How much is saved, and which cost barely changes?
5. What would go wrong if `editor.js` kept its own copy of the network?
