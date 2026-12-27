// Puts the models of buses and trains on the map. It is only loaded the first time 3D is switched on.
//
// The map lets us draw with its own graphics context, so buildings hide the buses behind
// them. It works in "mercator" units, where the whole world is 1 wide. Ours are metres from
// the middle of the location, with x to the east, y up and z to the south.

import * as THREE from "../vendor/three.module.min.js";
import { MercatorCoordinate } from "../vendor/maplibre-gl.mjs";
import { makeBus, modelFor } from "./bus-model.js";
import { makeCarriage } from "./train-model.js";

const LANE_M = 1.7;             // how far they drive from the middle of the road

const camera = new THREE.Camera();
// Trains in tunnels have a scene of their own, drawn over the ground and buildings.
const scene = makeScene(), underground = makeScene();

function makeScene() {
  const made = new THREE.Scene(), sun = new THREE.DirectionalLight("#ffffff", 1.9);
  sun.position.set(-14, 26, 18);
  made.add(new THREE.HemisphereLight("#ffffff", "#c9c5bb", 2.1), sun);
  return made;
}

let renderer = null, origin = null, unit = 1;
const models = new Map();       // "vehicle/carriage" -> { model, looks, angle, scene }

export const layer = {
  id: "buses-3d", type: "custom", renderingMode: "3d",
  onAdd(map, gl) {
    renderer = new THREE.WebGLRenderer({ canvas: map.getCanvas(), context: gl, antialias: true });
    renderer.autoClear = false;
  },
  render(gl, { defaultProjectionData }) {
    if (!origin || !models.size) return;
    const place = new THREE.Matrix4().set(unit, 0, 0, origin.x, 0, 0, unit, origin.y, 0, unit, 0, 0, 0, 0, 0, 1);
    camera.projectionMatrix = new THREE.Matrix4().fromArray(defaultProjectionData.mainMatrix).multiply(place);
    renderer.resetState();
    renderer.setViewport(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight);
    renderer.render(scene, camera);
    renderer.clearDepth();              // forget what is in front, so that tunnels can be seen into
    renderer.render(underground, camera);
    renderer.resetState();
  },
};

// Put a model at every place. A place is a vehicle from live.js, and may have `cars`, the places
// of its carriages. `metresPerPixel` is at the middle of the screen. Returns how much larger
// than life they are, and where each one is, now that it keeps to its side of the road.
export function setBuses(places, { centre, bigger, drivesOnRight }) {
  origin = MercatorCoordinate.fromLngLat(centre);
  unit = origin.meterInMercatorCoordinateUnits();
  const seen = new Set(), at = new Map();
  for (const place of places) {
    const { id, hop, cars } = place;
    (cars ?? [place]).forEach((car, i) => {
      const spot = setModel(`${id}/${i}`, hop, car, cars ? i : null, bigger, drivesOnRight);
      seen.add(`${id}/${i}`);
      if (!cars || i === Math.floor(cars.length / 2)) at.set(id, spot);
    });
  }
  for (const key of models.keys()) if (!seen.has(key)) remove(key);
  return { bigger, at };
}

// Put one bus or carriage in its place, and return where that is.
function setModel(key, hop, { lat, lon, from, to }, car, bigger, drivesOnRight) {
  const looks = `${hop.mode} ${hop.capacity} ${hop.color} ${hop.name} ${hop.under} ${drivesOnRight}`;
  const here = metres(lat, lon), a = metres(...from), b = metres(...to);
  const wanted = Math.atan2(a.z - b.z, b.x - a.x);
  let shown = models.get(key);
  if (shown?.looks !== looks) {
    remove(key);
    const model = car === null ? makeBus(modelFor(hop.capacity), hop.color, hop.name, drivesOnRight)
      : makeCarriage(hop.mode, car, hop.color, hop.name, drivesOnRight);
    // Tracks turn gradually, so carriages can face exactly along them.
    shown = { model, looks, angle: wanted, turns: car === null ? 0.25 : 1, scene: hop.under ? underground : scene };
    models.set(key, shown);
    shown.scene.add(model);
  }
  // Turn smoothly at corners, whichever way round is shorter.
  const turn = Math.atan2(Math.sin(wanted - shown.angle), Math.cos(wanted - shown.angle));
  shown.angle += turn * shown.turns;
  const lane = LANE_M * bigger * (drivesOnRight ? 1 : -1), { position, rotation, scale } = shown.model;
  position.set(here.x + Math.sin(shown.angle) * lane, 0, here.z + Math.cos(shown.angle) * lane);
  rotation.y = shown.angle;
  scale.set(bigger, bigger, drivesOnRight ? -bigger : bigger);
  const { lng, lat: north } = new MercatorCoordinate(origin.x + position.x * unit, origin.y + position.z * unit).toLngLat();
  return [lng, north];
}

function metres(lat, lon) {
  const { x, y } = MercatorCoordinate.fromLngLat([lon, lat]);
  return { x: (x - origin.x) / unit, z: (y - origin.y) / unit };
}

function remove(key) {
  const shown = models.get(key);
  if (!shown) return;
  shown.scene.remove(shown.model);      // its shapes are kept, because others share them
  models.delete(key);
}
