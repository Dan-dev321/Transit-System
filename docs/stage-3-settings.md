# How the settings and screens work

## Settings

Press the gear. Most people only need a few settings, so each page adds to the one before.

| Page | What's on it |
|---|---|
| Everyday | Ticket price, willingness, how much people go out, and traffic |
| Advanced | Dropdowns for prices, running costs, building costs, visitors and commuters, and visuals |
| Every setting | A wide panel with everything, and a search box |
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

The page builds itself from the list in `settings.py`. To add a setting, add it there and use it: the page doesn't need changing. `page=` says which is the simplest page to show it on. If you leave it out, it only appears under **Every setting**.

### Visuals and speed

The last dropdown is about drawing, not the simulation. If the map feels slow, choose **Balanced** or **Fastest**. On a high-resolution screen, reducing the sharpness helps most, because it cuts the number of pixels to a quarter. These choices live in `visuals.js` and are kept in your browser. They never change the results. The side of the road that buses drive on in 3D is here too.

### Be careful with the ones about choices

The settings marked `fitted=True` were matched to Kilkenny's real buses. If you change one, a warning appears, because the passenger numbers no longer have anything real behind them.

## Watch and Edit

`web/static/js/` has one file for each part of the page.

| File | What it does |
|---|---|
| `screen.js` | Which mode, drawer and map view are showing |
| `plan.js` | The open network, and every change to it |
| `watch.js` | Watch mode, and the card for a route |
| `symbols.js`, `ui.js` | The symbols on buttons, and small pieces that several files use, such as the bars for each hour |
| `tracks.js` | Laying [tracks](stage-3-tracks.md), in Edit mode |
| `editor.js`, `timetable.js` | Edit mode, and its card for buses and times |
| `live.js`, `live-map.js` | The [live world](stage-3-live-world.md): its clock, and drawing what moves |
| `results.js`, `settings.js`, `garage.js`, `demand.js`, `buildings.js` | One drawer each |
| `visuals.js` | How much is drawn |
| `view-3d.js`, `buses-3d.js`, `bus-model.js`, `train-model.js` | The [3D view](stage-3-3d.md) |
| `events.js`, `events-map.js` | The [Events tab](stage-3-events.md) |
| `locations.js`, `plan-list.js` | The drawer under the green sign |
| `network-map.js`, `results-map.js`, `demand-map.js`, `map.js` | Drawing on the map |

Two ideas keep these apart:

1. **One place for each kind of state.** Only `screen.js` knows what is open and only `plan.js` holds the network. Everything else asks them.
2. **Announcing changes.** `plan.js` doesn't know who shows the network. It calls everyone who asked to be told, using `onPlanChange`. A new part of the page can listen without changing `plan.js`.

Watch mode is safe because dragging is switched off in one place: `canDrag` in `main.js`.

## Check your understanding

1. Should "the price of parking" belong to a plan or to a place? What if the council running the buses also sets it?
2. In `make_rules`, why does the order of the two sets of changes not matter?
3. Raise the fare from €1.50 in steps. Where is the income highest? Is that the best fare for the town?
4. Give a quiet route the 20-seat bus. How much is saved, and which cost barely changes?
5. What would go wrong if `editor.js` kept its own copy of the network?
