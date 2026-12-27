// What the models of buses and trains have in common.
//
// Every model is made of simple shapes, merged into one with its colour stored at each corner.
// Drawing it is then a single instruction to the graphics card, not one for each window.

import * as THREE from "../vendor/three.module.min.js";

export const GLASS = "#22343f", DARK = "#2a3338", ROOF = "#f3f5f4", VENT = "#d5dbdc", LAMP = "#fff6d8", BRAKE = "#c4123a";
export const material = new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide });

// `parts` is a list of [shape, colour].
export function merge(parts) {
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

// A route's name in lights. Models that are mirrored need their words mirrored back.
const signs = new Map();
export function lettering(name, isMirrored) {
  const key = `${name} ${isMirrored}`;
  if (!signs.has(key)) {
    const canvas = Object.assign(document.createElement("canvas"), { width: 256, height: 44 });
    const pen = canvas.getContext("2d");
    pen.fillStyle = "#11181c";
    pen.fillRect(0, 0, 256, 44);
    if (isMirrored) {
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
  return signs.get(key);
}
