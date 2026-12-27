# How the 3D view works

Press **3D**, under the zoom buttons. The map tilts, buildings stand up, and close to the ground the buses are models. Hold the right mouse button and drag to turn the map. Press **3D** again to go back.

It only changes what you see. The simulation doesn't know that it exists.

| How close you are | Buses are |
|---|---|
| Far away | Pictures with a number, as in 2D |
| Close | Models that you can click and follow |

There are three models: small, single-decker and double-decker. The model depends on how many people fit, so a vehicle of your own gets the nearest one. In countries that drive on the right, change **Side of the road, in 3D** under **Settings > Advanced > Visuals and speed**. The doors change sides too.

## The path through the code

    view-3d.js      the button, and which view is on
        │
    map.js          tilts the map and swaps flat buildings for solid ones
    buses-3d.js     puts a model at each bus's place, facing the right way
        │
    bus-model.js    builds one bus out of boxes and cylinders

## The ideas worth understanding

### 1. Buildings are stretched upwards

The map already knew the outline of every building. In 3D it pulls each outline up into a solid shape. Where OpenStreetMap says how many floors there are, each counts as 3.2 metres. Where it doesn't, the height is a guess from what the building is used for. Don't use it to judge a view or a shadow.

### 2. Two programs share one picture

MapLibre draws the map, and three.js draws the buses. Both draw on the same canvas and share its **depth buffer**, which remembers how far away each pixel is. That is why a building hides a bus behind it, although neither program knows about the other's shapes.

### 3. From metres to the screen

A bus model is measured in metres. The map measures the whole world as 1 wide. Written with matrices, a point goes through

    screen = map × place × bus × point

- `bus` turns the model to face the way it is going, and moves it to its spot
- `place` shrinks metres to the map's units
- `map` is the map's own matrix, with the tilt, turn and zoom

Matrix multiplication isn't commutative. Swap `bus` and `place` and the buses end up in the wrong place.

### 4. Turning the short way round

A bus at 350° that should face 10° must turn 20°, not −340°. `atan2(sin d, cos d)` gives the same angle as `d`, but always between −180° and 180°.

### 5. Larger than life

A 12-metre bus would be a few pixels long from above the rooftops. So buses are never drawn shorter than 54 pixels, and only have their true size when you are very close.

## Adding a tram or a train

Write another function like `makeBus` in `bus-model.js`, and choose it in `modelFor`. Nothing else in the 3D view needs to know what kind of vehicle it is.

## If it is slow

A tilted map shows much more of the town than a flat one. Zoom in, or choose **Balanced** or **Fastest** under **Settings > Advanced > Visuals and speed**.

## Check your understanding

1. Why is the bus model kept at (0, 0, 0) while it is being built?
2. What would you see if the two programs didn't share a depth buffer?
3. Work out `atan2(sin d, cos d)` for d = −340°.
4. Why are positions measured from the middle of the screen, and not from the edge of the world? Think about how many digits a computer keeps.
