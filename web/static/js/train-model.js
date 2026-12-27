// Builds the carriages of trams and trains, in the same way as bus-model.js. Each carriage is
// a model of its own, so that a long train can bend round a curve.

import * as THREE from "../vendor/three.module.min.js";
import { GAP_M, TRAINS } from "./train-shape.js";
import { BRAKE, DARK, GLASS, LAMP, ROOF, VENT, lettering, material, merge } from "./model-parts.js";

const PALE = "#eef1f1";

const bodies = new Map();

// Carriage number `car`, counting from the front.
export function makeCarriage(mode, car, color, name, drivesOnRight) {
  const size = TRAINS[mode], end = car === 0 ? 1 : car === size.cars - 1 ? -1 : 0;
  const looks = `${mode} ${end} ${color} ${car === size.wire}`;
  if (!bodies.has(looks)) bodies.set(looks, build(mode, size, end, color, car === size.wire));
  const carriage = new THREE.Group();
  carriage.add(new THREE.Mesh(bodies.get(looks), material));
  if (end === 1) carriage.add(sign(size, name, drivesOnRight));
  return carriage;
}

// `end` is 1 for the front carriage, -1 for the back one, and 0 in between.
function build(mode, size, end, color, hasWire) {
  const { length, width, height, floor, shoulder, nose, doors, sill } = size, half = length / 2;
  const parts = [];
  const box = (x, y, z, l, h, w, paint, lean = 0) => {
    parts.push([new THREE.BoxGeometry(l, h, w).rotateZ(lean).translate(x, y, z), paint]);
  };
  const isTram = mode === "tram", body = isTram ? color : PALE, trim = isTram ? PALE : color;

  // The cross-section, pushed out along the carriage.
  const across = (grow) => new THREE.Shape([
    [-width / 2 - grow, floor], [width / 2 + grow, floor], [width / 2 + grow, height - shoulder],
    [width / 2 - shoulder * 0.7 + grow, height + grow], [-width / 2 + shoulder * 0.7 - grow, height + grow], [-width / 2 - grow, height - shoulder],
  ].map(([z, y]) => new THREE.Vector2(z, y)));
  const tube = (from, to, grow, paint) => {
    parts.push([new THREE.ExtrudeGeometry(across(grow), { depth: to - from, bevelEnabled: false }).rotateY(Math.PI / 2).translate(from, 0, 0), paint]);
  };
  const back = end === -1 ? -half + nose : -half, front = end === 1 ? half - nose : half;
  tube(back, front, 0, body);
  if (end) parts.push(...noseParts(size, end, color));
  box((back + front) / 2, height + 0.04, 0, front - back - 0.4, 0.12, width - shoulder * 1.4 - 0.3, ROOF);

  // A band of windows on each side, with the doors cut into it.
  const top = height - shoulder - 0.12, from = back + 0.35, to = front - 0.35;
  for (const side of [-1, 1]) {
    const wall = side * width / 2;
    const edges = [from, ...doors.flatMap((door) => [door - 0.85, door + 0.85]), to];
    for (let i = 0; i < edges.length; i += 2) {
      const wide = edges[i + 1] - edges[i];
      if (wide > 0.5) box((edges[i] + edges[i + 1]) / 2, (sill + top) / 2, wall, wide, top - sill, 0.14, GLASS);
    }
    for (const door of doors) {
      box(door, (floor + 0.1 + top) / 2, wall, 1.45, top - floor - 0.1, 0.18, isTram ? DARK : trim);
      for (const leaf of [-0.36, 0.36]) box(door + leaf, (sill + top) / 2 + 0.05, wall, 0.5, top - sill - 0.25, 0.3, GLASS);
    }
    box((back + front) / 2, floor + 0.2, wall, front - back, 0.26, 0.12, trim);      // a stripe along the bottom
  }

  // What it stands on.
  for (const x of [-half * 0.62, half * 0.62]) {
    box(x, floor / 2 + 0.12, 0, isTram ? 1.7 : 2.6, floor + 0.1, width - 0.5, DARK);
  }
  if (end !== -1) box(-half - GAP_M / 2, floor + (height - floor) * 0.42, 0, GAP_M + 0.3, (height - floor) * 0.78, width - 0.7, DARK);     // the way through

  if (hasWire) {                              // a pantograph, for overhead power
    box(-0.55, height + 0.5, 0, 1.5, 0.08, 0.1, DARK, 0.65);
    box(-0.55, height + 1.2, 0, 1.5, 0.08, 0.1, DARK, -0.65);
    box(0, height + 1.65, 0, 0.16, 0.08, 1.5, DARK);
    box(-1.2, height + 0.14, 0, 1, 0.16, 1.1, VENT);
  } else if (mode !== "underground") box(0, height + 0.2, 0, 2.6, 0.28, width - 1.3, VENT);
  return merge(parts);
}

// The sloping end, with its windscreen and lights, as a list of parts. The bottom half comes
// forwards to a bumper, and the windscreen leans back from it to the roof.
function noseParts({ length, width, height, floor, nose, sill }, end, paint) {
  const half = length / 2, chest = sill - 0.12, lean = Math.atan2(nose * 0.8, height - chest), tall = Math.hypot(nose * 0.8, height - chest);
  const side = new THREE.Shape([[half - nose, floor], [half - 0.1, floor], [half, floor + 0.3], [half - nose * 0.2, chest], [half - nose, height]]
    .map(([x, y]) => new THREE.Vector2(x, y)));
  const parts = [[new THREE.ExtrudeGeometry(side, { depth: width - 0.3, bevelEnabled: true, bevelSize: 0.05, bevelThickness: 0.15, bevelSegments: 1 })
    .translate(0, 0, -width / 2 + 0.15), paint]];
  const add = (x, y, z, l, h, w, colour, tilt = 0) => parts.push([new THREE.BoxGeometry(l, h, w).rotateZ(tilt).translate(x, y, z), colour]);
  add(half - nose * 0.6, (chest + height) / 2, 0, 0.16, tall * 0.8, width - 0.4, GLASS, lean);
  for (const z of [-1, 1]) add(half - 0.06, floor + 0.42, z * (width / 2 - 0.45), 0.2, 0.2, 0.42, end > 0 ? LAMP : BRAKE);
  add(half - 0.02, floor + 0.08, 0, 0.16, 0.2, width - 0.5, DARK);
  if (end < 0) for (const [shape] of parts) shape.rotateY(Math.PI);
  return parts;
}

function sign({ length, width, height, nose, sill }, name, isMirrored) {
  const plate = new THREE.Mesh(new THREE.PlaneGeometry(width - 1, 0.36), lettering(name, isMirrored));
  const lean = Math.atan2(nose * 0.8, height - sill + 0.12);
  plate.position.set(length / 2 - nose * 0.82 + 0.12, height - 0.24, 0);
  plate.rotation.set(0, Math.PI / 2, 0);
  plate.rotateX(-lean);
  return plate;
}
