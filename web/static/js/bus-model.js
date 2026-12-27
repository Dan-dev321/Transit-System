// Builds a simple 3D bus out of flat-coloured shapes. Everything is in metres: x is forwards,
// y is up and z is to the right.
//
// Every shape is then merged into one, with its colour stored at each corner. Drawing a bus
// is then a single instruction to the graphics card, not one for each window and wheel.

import * as THREE from "../vendor/three.module.min.js";

const GLASS = "#22343f", DARK = "#2a3338", TYRE = "#1c2124", HUB = "#aab4b9", ROOF = "#f3f5f4", VENT = "#d5dbdc", LAMP = "#fff6d8", BRAKE = "#c4123a";

// `slope` is how far the front leans back, and `doors` is where they are along the left side.
const MODELS = {
  small: { length: 7.2, width: 2.2, height: 2.75, slope: 0.55, decks: 1, wheel: 0.4, axles: [2.25, -2.15], vents: [-0.9], doors: [2.35] },
  large: { length: 12, width: 2.55, height: 3.05, slope: 0.28, decks: 1, wheel: 0.49, axles: [3.45, -3], vents: [2.6, -3.8], doors: [5, -0.6] },
  double: { length: 10.8, width: 2.55, height: 4.3, slope: 0.3, decks: 2, wheel: 0.49, axles: [2.85, -2.4], vents: [2, -3.2], doors: [4.4] },
};

// Which model suits a vehicle with room for this many people.
export const modelFor = (capacity) => (capacity <= 35 ? "small" : capacity <= 80 ? "large" : "double");
export const lengthOf = (model) => MODELS[model].length;
export const heightOf = (model) => MODELS[model].height;

const material = new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide });
const bodies = new Map(), signs = new Map();

// A bus painted in a route's colour, with its name on the front. Buses that look the same
// share their shapes. With `drivesOnRight`, the doors are on the other side.
export function makeBus(model, color, name, drivesOnRight) {
  const looks = `${model} ${color}`;
  if (!bodies.has(looks)) bodies.set(looks, buildBody(MODELS[model], color));
  const bus = new THREE.Group();
  bus.add(new THREE.Mesh(bodies.get(looks), material));
  bus.add(makeSign(MODELS[model], name, drivesOnRight));
  if (drivesOnRight) bus.scale.z = -1;
  return bus;
}

function buildBody(size, color) {
  const { length, width, height, slope, decks, wheel, axles, vents, doors } = size, front = length / 2;
  const parts = [];           // [shape, colour]
  // Everything stands out by at least 6 cm. Any less, and it flickers from far away.
  const box = (x, y, z, l, h, w, paint, lean = 0) => {
    parts.push([new THREE.BoxGeometry(l, h, w).rotateZ(lean).translate(x, y, z), paint]);
  };
  parts.push([shell(size), color]);
  box(0, 0.42, 0, length - 0.5, 0.24, width + 0.12, DARK);                                            // skirt
  box(-0.1 - slope / 2, height + 0.03, 0, length - slope - 0.75, 0.14, width - 0.5, ROOF);
  for (const x of vents) box(x, height + 0.17, 0, 1.5, 0.26, 1.25, VENT);

  // Windows on each deck, split by pillars and leaving gaps for the doors on the left.
  for (let deck = 0; deck < decks; deck += 1) {
    const middle = decks === 1 ? height - 0.98 : 1.62 + deck * 1.72, tall = decks === 1 ? 0.95 : 0.85;
    const back = -front + 0.45, ahead = front - 0.62 - slope * (deck ? 0.95 : 0.6);
    const panes = Math.round((ahead - back) / 1.45), step = (ahead - back) / panes;
    for (const side of [-1, 1]) {
      for (let i = 0; i < panes; i += 1) {
        const x = back + step * (i + 0.5);
        const isDoor = side < 0 && deck === 0 && doors.some((door) => Math.abs(door - x) < step / 2 + 0.55);
        if (!isDoor) box(x, middle, side * width / 2, step - 0.12, tall, 0.13, GLASS);
      }
    }
    box(-front, middle, 0, 0.13, tall * 0.85, width - 0.5, GLASS);
  }
  for (const x of doors) {
    for (const half of [-0.29, 0.29]) box(x + half, 1.36, -width / 2, 0.51, 1.95, 0.16, GLASS);
  }

  const windscreen = (low, high) => {
    const [x, y, lean] = onFront(size, (low + high) / 2, 0.02);
    box(x, y, 0, 0.13, high - low, width - 0.32, GLASS, lean);
  };
  windscreen(1.12, signHeight(size) - 0.2);
  if (decks === 2) windscreen(2.86, height - 0.42);

  for (const side of [-1, 1]) {
    box(front, 0.8, side * (width / 2 - 0.36), 0.14, 0.18, 0.36, LAMP);
    box(-front, 0.85, side * (width / 2 - 0.25), 0.14, 0.4, 0.16, BRAKE);
    box(front - 0.12, decks === 1 ? height - 1 : 2, side * (width / 2 + 0.17), 0.1, 0.42, 0.16, DARK);        // mirrors
    for (const x of axles) {
      for (const [radius, thick, paint] of [[wheel + 0.1, 0.14, DARK], [wheel, 0.26, TYRE], [wheel * 0.5, 0.38, HUB]]) {
        parts.push([new THREE.CylinderGeometry(radius, radius, thick, 14).rotateX(Math.PI / 2).translate(x, wheel, side * (width / 2 + 0.01)), paint]);
      }
    }
  }
  return merge(parts);
}

// The bodywork seen from the side, pushed out to the width of the bus with softened edges.
function shell({ length, width, height, slope }) {
  const front = length / 2, floor = 0.32, soft = 0.13;
  const side = new THREE.Shape([
    [-front + soft, floor], [front - soft, floor], [front - soft, 1.05], [front - soft - slope, height - soft - 0.1],
    [front - soft - slope - 0.25, height - soft], [-front + soft + 0.12, height - soft], [-front + soft, height - soft - 0.15],
  ].map(([x, y]) => new THREE.Vector2(x, y)));
  return new THREE.ExtrudeGeometry(side, { depth: width - 2 * soft, bevelEnabled: true, bevelSize: soft, bevelThickness: soft, bevelSegments: 2 })
    .translate(0, 0, -width / 2 + soft);
}

// A point on the sloping front at some height: [x, y, how far it leans].
function onFront({ length, height, slope }, y, out) {
  return [length / 2 + out - slope * (y - 1.05) / (height - 1.28), y, Math.atan2(slope, height - 1.25)];
}

const signHeight = ({ decks, height }) => (decks === 1 ? height - 0.42 : 2.52);

// The route's name in lights.
function makeSign(size, name, isMirrored) {
  const key = `${name} ${isMirrored}`;
  if (!signs.has(key)) {
    const canvas = Object.assign(document.createElement("canvas"), { width: 256, height: 44 });
    const pen = canvas.getContext("2d");
    pen.fillStyle = "#11181c";
    pen.fillRect(0, 0, 256, 44);
    if (isMirrored) {                   // the whole bus is mirrored, so mirror the words back
      pen.translate(256, 0);
      pen.scale(-1, 1);
    }
    pen.fillStyle = "#ffcb1f";
    pen.font = '700 34px "Overpass", sans-serif';
    pen.textAlign = "center";
    pen.textBaseline = "middle";
    pen.fillText(name, 128, 24, 244);
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    signs.set(key, new THREE.MeshBasicMaterial({ map: texture, side: THREE.DoubleSide }));
  }
  const sign = new THREE.Mesh(new THREE.PlaneGeometry(size.width - 0.5, 0.34), signs.get(key));
  const [x, y, lean] = onFront(size, signHeight(size), 0.09);
  sign.position.set(x, y, 0);
  sign.rotation.set(0, Math.PI / 2, 0);
  sign.rotateX(-lean);
  return sign;
}

function merge(parts) {
  const positions = [], normals = [], colors = [], paint = new THREE.Color();
  for (const [shape, color] of parts) {
    const loose = shape.index ? shape.toNonIndexed() : shape;
    paint.set(color);
    const { position, normal } = loose.attributes;
    for (let i = 0; i < position.count; i += 1) {
      positions.push(position.getX(i), position.getY(i), position.getZ(i));
      normals.push(normal.getX(i), normal.getY(i), normal.getZ(i));
      colors.push(paint.r, paint.g, paint.b);
    }
  }
  const merged = new THREE.BufferGeometry();
  for (const [name, values] of [["position", positions], ["normal", normals], ["color", colors]]) {
    merged.setAttribute(name, new THREE.Float32BufferAttribute(values, 3));
  }
  return merged;
}
