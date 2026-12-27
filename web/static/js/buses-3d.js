// Puts the bus models on the map. It is only loaded the first time 3D is switched on.
//
// The map lets us draw with its own graphics context, so buildings hide the buses behind
// them. It works in "mercator" units, where the whole world is 1 wide. Ours are metres from
// the middle of the location, with x to the east, y up and z to the south.

import * as THREE from "../vendor/three.module.min.js";
import { MercatorCoordinate } from "../vendor/maplibre-gl.mjs";
import { lengthOf, makeBus, modelFor } from "./bus-model.js";

const SHORTEST_PX = 54;         // buses are drawn larger than life when this is longer than they'd be
const LANE_M = 1.7;             // how far they drive from the middle of the road

const scene = new THREE.Scene(), camera = new THREE.Camera();
scene.add(new THREE.HemisphereLight("#ffffff", "#c9c5bb", 2.1));
const sun = new THREE.DirectionalLight("#ffffff", 1.9);
sun.position.set(-14, 26, 18);
scene.add(sun);

let renderer = null, origin = null, unit = 1;
const buses = new Map();        // vehicle id -> { bus, looks, angle }

export const layer = {
  id: "buses-3d", type: "custom", renderingMode: "3d",
  onAdd(map, gl) {
    renderer = new THREE.WebGLRenderer({ canvas: map.getCanvas(), context: gl, antialias: true });
    renderer.autoClear = false;
  },
  render(gl, { defaultProjectionData }) {
    if (!origin || !buses.size) return;
    const place = new THREE.Matrix4().set(unit, 0, 0, origin.x, 0, 0, unit, origin.y, 0, unit, 0, 0, 0, 0, 0, 1);
    camera.projectionMatrix = new THREE.Matrix4().fromArray(defaultProjectionData.mainMatrix).multiply(place);
    renderer.resetState();
    renderer.setViewport(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight);
    renderer.render(scene, camera);
    renderer.resetState();
  },
};

// Put a bus at every place. `metresPerPixel` is at the middle of the screen. Returns how much
// larger than life they are, and where each one is, now that it keeps to its side of the road.
export function setBuses(places, { centre, metresPerPixel, drivesOnRight }) {
  origin = MercatorCoordinate.fromLngLat(centre);
  unit = origin.meterInMercatorCoordinateUnits();
  const bigger = Math.max(1, SHORTEST_PX * metresPerPixel / lengthOf("large"));
  const seen = new Set(), at = new Map();
  for (const { id, hop, from, to, lat, lon } of places) {
    seen.add(id);
    const model = modelFor(hop.capacity), looks = `${model} ${hop.color} ${hop.name} ${drivesOnRight}`;
    const here = metres(lat, lon), a = metres(...from), b = metres(...to);
    const wanted = Math.atan2(a.z - b.z, b.x - a.x);
    let shown = buses.get(id);
    if (shown?.looks !== looks) {
      remove(id);
      shown = { bus: makeBus(model, hop.color, hop.name, drivesOnRight), looks, angle: wanted };
      buses.set(id, shown);
      scene.add(shown.bus);
    }
    // Turn smoothly at corners, whichever way round is shorter.
    const turn = Math.atan2(Math.sin(wanted - shown.angle), Math.cos(wanted - shown.angle));
    shown.angle += turn * 0.25;
    const lane = LANE_M * bigger * (drivesOnRight ? 1 : -1);
    shown.bus.position.set(here.x + Math.sin(shown.angle) * lane, 0, here.z + Math.cos(shown.angle) * lane);
    const { lng, lat: north } = new MercatorCoordinate(origin.x + shown.bus.position.x * unit, origin.y + shown.bus.position.z * unit).toLngLat();
    at.set(id, [lng, north]);
    shown.bus.rotation.y = shown.angle;
    shown.bus.scale.set(bigger, bigger, drivesOnRight ? -bigger : bigger);
  }
  for (const id of buses.keys()) if (!seen.has(id)) remove(id);
  return { bigger, at };
}

function metres(lat, lon) {
  const { x, y } = MercatorCoordinate.fromLngLat([lon, lat]);
  return { x: (x - origin.x) / unit, z: (y - origin.y) / unit };
}

function remove(id) {
  if (!buses.has(id)) return;
  scene.remove(buses.get(id).bus);      // its shapes are kept, because others share them
  buses.delete(id);
}
