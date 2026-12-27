// Draws the vehicles and the people waiting for them.
//
// They move all the time, so they are painted on a sheet of their own on top of the map. The
// map underneath only has to redraw when it is moved.
//
// How much is drawn depends on how close you are:
//   far away    a dot for each vehicle
//   closer      a picture of it, with how many are on board and how many fit
//   closest     its shape from above, and some of the people waiting. In 3D, it is a model
//
// People waiting are drawn in the colour of the route they want. Those with two colours will
// take either.

import * as live from "./live.js";
import { maplibreMap as map } from "./map.js";
import { carsOf, isTrain, spacingOf, widthOf } from "./train-shape.js";
import { network, plan, routeCalled } from "./plan.js";
import { isEditing, isNetworkShown } from "./screen.js";
import { buses3D } from "./view-3d.js";
import { visuals } from "./visuals.js";

const PICTURES_FROM = 11, ABOVE_FROM = 16, PEOPLE_FROM = 16, COUNTS_FROM = 13.2;
const SHORTEST_PX = 54, BUS_M = 12;
const MANY = 15;                // with more vehicles than this, dots are kept for longer
const INK = "#1b2a33", RED = "#c4123a", YELLOW = "#ffcb1f";

const sheet = document.createElement("canvas");
sheet.id = "live";
const pen = sheet.getContext("2d");
let drawn = [];                 // where each vehicle was last painted: { id, x, y, reach }
let selected = null, followed = null;

export function addLiveLayer() {
  map.getCanvasContainer().append(sheet);
  live.onPaint(paint);
  map.on("move", live.paintSoon);
  map.on("resize", live.paintSoon);
  map.on("dragstart", () => { followed = null; });
}

export const select = (id) => { selected = id; };
export const isFollowing = (id) => followed === id;
export function follow(id) {
  followed = id;
  const place = id && live.whereIs(id);
  if (place) map.jumpTo({ center: [place.lon, place.lat], zoom: Math.max(map.getZoom(), 15) });
}

// The id of the vehicle at a point on the screen, or null.
export function vehicleAt({ x, y }) {
  const near = drawn.map((v) => ({ id: v.id, away: Math.hypot((v.x - x) * 0.7, v.y - y) / v.reach })).filter(({ away }) => away < 1);
  return near.sort((a, b) => a.away - b.away)[0]?.id ?? null;
}

// ---------------------------------------------------------------- painting

function paint() {
  const { clientWidth: width, clientHeight: height } = map.getContainer();
  const sharp = Math.min(window.devicePixelRatio || 1, visuals.sharpness);
  if (sheet.width !== Math.round(width * sharp) || sheet.height !== Math.round(height * sharp)) {
    sheet.width = Math.round(width * sharp);
    sheet.height = Math.round(height * sharp);
    sheet.style.width = `${width}px`;
    sheet.style.height = `${height}px`;
  }
  pen.setTransform(sharp, 0, 0, sharp, 0, 0);
  pen.clearRect(0, 0, width, height);
  drawn = [];
  if (!plan.answer || !isNetworkShown()) {
    drawModels([]);
    return;
  }

  const places = live.allVehicles();
  const bigger = Math.max(1, SHORTEST_PX * metresPerPixel() / BUS_M);       // never too small to make out
  if (followed) {
    const place = places.find(({ id }) => id === followed);
    if (place) map.jumpTo({ center: [place.lon, place.lat] });
  }
  const zoom = map.getZoom();
  const onScreen = (p) => p.x > -40 && p.y > -40 && p.x < width + 40 && p.y < height + 40;

  pen.textAlign = "center";
  pen.textBaseline = "middle";
  pen.globalAlpha = isEditing() ? 0.5 : 1;       // the routes matter more while editing
  for (const stop of network().stops) {
    const waiting = live.waitingFor(stop.id), isMarked = live.isMarked(stop.id);
    if (!waiting.length && !isMarked) continue;
    const p = map.project([stop.lon, stop.lat]);
    if (onScreen(p)) drawQueue(p, waiting, isMarked, zoom);
  }
  const asDots = !visuals.pictures || zoom < PICTURES_FROM || (places.length > MANY && zoom < PICTURES_FROM + 2);
  const isClose = !asDots && zoom >= ABOVE_FROM;
  if (isClose) {
    for (const place of places) {
      const { mode } = place.hop;
      if (isTrain(mode)) place.cars = live.carriages(place, carsOf(mode), spacingOf(mode) * bigger);
    }
  }
  const models = drawModels(isClose ? places : [], bigger);
  // The selected one is painted last, so that it is never covered.
  for (const place of places.sort((a, b) => (a.id === selected) - (b.id === selected))) {
    const p = map.project(models?.at.get(place.id) ?? [place.lon, place.lat]);
    if (!onScreen(p)) continue;
    // The middle of a model is above the road.
    const height = models ? models.bigger * 3.2 / metresPerPixel() * Math.sin(map.getPitch() * Math.PI / 180) : 0;
    drawn.push({ id: place.id, x: p.x, y: p.y - height / 2, reach: 17 + height });
    const usual = pen.globalAlpha;
    if (place.hop.under && !models) pen.globalAlpha = usual * 0.6;         // it is in a tunnel
    if (asDots) drawDot(p, place);
    else if (!isClose) drawPicture(p, place);
    else if (models) labelVehicle(place, p.x, p.y - height * 1.45 - 16);
    else drawFromAbove(p, place, bigger);
    pen.globalAlpha = usual;
  }
  pen.globalAlpha = 1;
}

const metresPerPixel = () => 40075016 * Math.cos(map.getCenter().lat * Math.PI / 180) / (512 * 2 ** map.getZoom());

// In 3D, hand the vehicles to buses-3d.js. Returns what it says about them, or null if they
// have to be drawn flat.
let modelsShown = 0;
function drawModels(places, bigger = 1) {
  const models = buses3D();
  if (!models || (!places.length && !modelsShown)) return null;
  modelsShown = places.length;
  const shown = models.setBuses(places, { centre: map.getCenter().wrap(), bigger, drivesOnRight: Boolean(visuals.right) });
  map.triggerRepaint();
  return places.length ? shown : null;
}

// How full it is, with a frame if it is the chosen one.
function labelVehicle({ id, hop, on, restsUntil }, x, y) {
  const text = restsUntil && !on ? `Leaves ${live.timeOfDay(restsUntil)}` : `${on}/${hop.capacity}`;
  if (id === selected) {
    pen.font = '700 12px "Overpass"';
    const width = pen.measureText(text).width + 18;
    box(x - width / 2, y - 12.5, width, 25, 6);
    pen.fillStyle = YELLOW;
    pen.fill();
  }
  label(text, x, y, on >= hop.capacity ? RED : INK);
}

function drawDot({ x, y }, { id, hop }) {
  pen.beginPath();
  pen.arc(x, y, id === selected ? 7 : 5, 0, 7);
  pen.fillStyle = hop.color;
  pen.fill();
  outline(id === selected ? YELLOW : "white", 2);
}

// A bus from the side, wide enough for its numbers.
function drawPicture({ x, y }, { id, hop, on, restsUntil }) {
  const text = restsUntil && !on ? "Break" : `${on}/${hop.capacity}`;
  pen.font = '700 12px "Overpass"';
  const width = Math.max(40, pen.measureText(text).width + 14), left = x - width / 2, top = y - 12;
  pen.fillStyle = INK;
  for (const wheel of [left + 9, left + width - 9]) {
    pen.beginPath();
    pen.arc(wheel, top + 21, 3.6, 0, 7);
    pen.fill();
  }
  box(left, top, width, 20, 4);
  pen.fillStyle = hop.color;
  pen.fill();
  outline(id === selected ? YELLOW : "white", id === selected ? 3 : 1.5);
  pen.fillStyle = "white";
  pen.fillText(text, x, top + 9);
  drawFullness(on, hop.capacity, left + 4, top + 15.5, width - 8);
}

// Its shape from above, to scale once you are close enough. A train is several shapes.
function drawFromAbove({ x, y }, place, bigger) {
  const { hop, cars } = place, scale = bigger / metresPerPixel();
  if (cars) {
    const length = (spacingOf(hop.mode) - 0.6) * scale, width = widthOf(hop.mode) * 1.3 * scale;
    cars.forEach((car, i) => drawShape(map.project([car.lon, car.lat]), car, place, length, width, i === 0));
    labelVehicle(place, x, y - Math.max(width, 14) - 12);
    return;
  }
  const length = (5.5 + Math.min(hop.capacity, 110) * 0.085) * scale, width = 3.6 * scale;
  drawShape({ x, y }, place, place, length, width, true);
  labelVehicle(place, x, y - Math.max(width, length * 0.35) - 12);
}

function drawShape({ x, y }, { from, to }, { id, hop }, length, width, isFront) {
  const a = map.project([from[1], from[0]]), b = map.project([to[1], to[0]]);
  pen.save();
  pen.translate(x, y);
  pen.rotate(Math.atan2(b.y - a.y, b.x - a.x));
  box(-length / 2, -width / 2, length, width, width * 0.22);
  pen.fillStyle = hop.color;
  pen.fill();
  outline(id === selected ? YELLOW : "white", id === selected ? 4.5 : 3);
  if (isFront) {
    pen.fillStyle = "#dfeef5";                                // the windscreen shows which way it is going
    box(length / 2 - width * 0.42, -width * 0.38, width * 0.26, width * 0.76, width * 0.08);
    pen.fill();
  }
  pen.fillStyle = "rgb(255 255 255 / .28)";                   // hatches on the roof
  for (const middle of [-0.3, 0.12]) pen.fillRect(length * middle, -width * 0.2, length * 0.12, width * 0.4);
  pen.restore();
}

function drawFullness(on, capacity, left, top, width) {
  pen.fillStyle = "rgb(0 0 0 / .35)";
  pen.fillRect(left, top, width, 2.5);
  pen.fillStyle = on >= capacity ? YELLOW : "white";
  pen.fillRect(left, top, width * Math.min(1, on / capacity), 2.5);
}

const colorsOf = (wants) => wants.split(",").map((id) => routeCalled(id)?.color ?? INK).slice(0, 2);

function drawQueue({ x, y }, waiting, isMarked, zoom) {
  if (isMarked) {                       // somebody couldn't get on here
    pen.beginPath();
    pen.arc(x, y, zoom < COUNTS_FROM ? 8 : 15, 0, 7);
    outline(RED, 3.5);
  }
  if (!waiting.length || zoom < COUNTS_FROM) return;
  if (zoom < PEOPLE_FROM || !visuals.people) {
    drawCounts(x, y + 19, waiting);
    return;
  }
  // Only a few are drawn, which is enough to give the idea of a crowd. Each route's share of
  // them is the same as its share of the whole queue.
  const total = waiting.reduce((sum, [, people]) => sum + people, 0);
  const shown = Math.min(total, visuals.people), size = Math.min(2.2, 1 + (zoom - PEOPLE_FROM) * 0.5);
  let group = 0, reached = waiting[0][1];
  for (let i = 0; i < shown; i += 1) {
    while ((i + 0.5) * total / shown > reached && group < waiting.length - 1) reached += waiting[group += 1][1];
    const row = Math.floor(i / 6);
    drawPerson(x + (i % 6 - Math.min(shown - 1, 5) / 2) * 8 * size + (row % 2) * 4 * size, y + 22 + row * 9 * size, size, colorsOf(waiting[group][0]));
  }
  if (total > shown) drawCounts(x, y + 32 + Math.ceil(shown / 6) * 9 * size, waiting);
}

// A number for each route, side by side.
function drawCounts(x, y, waiting) {
  pen.font = '700 12px "Overpass"';
  const widths = waiting.map(([, people]) => pen.measureText(String(people)).width + 10);
  let left = x - widths.reduce((sum, width) => sum + width + 2, -2) / 2;
  waiting.forEach(([wants, people], i) => {
    const [color, other = color] = colorsOf(wants);
    box(left - 1, y - 9.5, widths[i] + 2, 19, 5);
    pen.fillStyle = "white";
    pen.fill();
    box(left, y - 8.5, widths[i], 17, 4);
    pen.fillStyle = color;
    pen.fill();
    if (other !== color) {              // either route will do
      pen.fillStyle = other;
      pen.fillRect(left, y + 4.5, widths[i], 4);
    }
    pen.fillStyle = "white";
    pen.fillText(String(people), left + widths[i] / 2, y + (other === color ? 1 : -1));
    left += widths[i] + 2;
  });
}

function drawPerson(x, y, size, [color, other = color]) {
  box(x - 2.6 * size, y - 1 * size, 5.2 * size, 7 * size, 2.4 * size);
  pen.fillStyle = color;
  pen.fill();
  if (other !== color) {
    box(x - 2.6 * size, y + 2.5 * size, 5.2 * size, 3.5 * size, [0, 0, 2.4 * size, 2.4 * size]);
    pen.fillStyle = other;
    pen.fill();
  }
  box(x - 2.6 * size, y - 1 * size, 5.2 * size, 7 * size, 2.4 * size);
  outline("white", 1);
  pen.beginPath();
  pen.arc(x, y - 3 * size, 2.2 * size, 0, 7);
  pen.fillStyle = "#d9a87c";
  pen.fill();
  outline("white", 1);
}

// ---------------------------------------------------------------- small helpers

function box(x, y, width, height, corner) {
  pen.beginPath();
  pen.roundRect(x, y, width, height, corner);
}

function outline(color, width) {
  pen.strokeStyle = color;
  pen.lineWidth = width;
  pen.stroke();
}

function label(text, x, y, color) {
  pen.font = '700 12px "Overpass"';
  const width = pen.measureText(text).width + 10;
  box(x - width / 2, y - 8.5, width, 17, 4);
  pen.fillStyle = color;
  pen.fill();
  pen.fillStyle = "white";
  pen.fillText(text, x, y + 1);
}
