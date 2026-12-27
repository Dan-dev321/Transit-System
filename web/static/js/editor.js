// Edit mode: drawing routes and moving stops. It only shows what is needed to do that,
// with one line about the effect. The full figures are in the Results drawer.

import * as api from "./api.js";
import { hideCard, showCard } from "./card.js";
import {
  change, lineOf, modeOf, moveStop, network, onPlanChange, plan, routeCalled, routesAt, run, stopCalled, undo, usesTracks, vehicleCalled,
  vehiclesFor,
} from "./plan.js";
import * as results from "./results.js";
import { isEditing, isOpen, onScreenChange, update } from "./screen.js";
import { vehicleOf } from "./garage.js";
import * as tracks from "./tracks.js";
import { describeShift, timetable } from "./timetable.js";
import { badge, binButton, byId, clock, count, euros, inputBox, redraw, roughly, showStatus, smallButton, textSpan } from "./ui.js";

const COLORS = ["#c2321f", "#1f6fb5", "#2c8a3d", "#8a3fa0", "#c96a00", "#0d8a8a", "#b0286f", "#6b5a2e"];

let editing = null;         // id of the route being changed
let insertAfter = null;     // position in the route to add the next stop after, or null for the end
let selectedStop = null;    // id of the stop whose card is shown
let showing = null;         // what the card is about: "stops", "timetable", or null for the chosen stop
let before = null;          // the results when this route was opened, to compare with

export const editedRoute = () => editing;
export const chosenStop = () => selectedStop;
let whenSelected = () => {};
export const onSelect = (action) => { whenSelected = action; };

const changeRoute = (edit) => run(() => editing && change((copy) => edit(routeCalled(editing, copy))));

// Choose a route to work on, or none.
export function edit(id) {
  tracks.stop();
  byId("route-kinds").hidden = true;
  editing = id;
  insertAfter = selectedStop = null;
  showing = null;
  before = results.current();
  if (!isEditing() || isOpen("locations")) update({ mode: "edit", drawer: null });
  else draw();
  whenSelected();
}

function selectStop(id) {
  selectedStop = id;
  if (id) insertAfter = null;
  showing = null;
  if (isOpen("locations")) update({ drawer: null });
  else draw();
  whenSelected();
}

// ---------------------------------------------------------------- drawing

function draw() {
  if (!isEditing() || !plan.answer) return;
  // What was being edited may have just been deleted, by this change or by Undo.
  if (editing && !routeCalled(editing)) editing = null;
  if (!editing) showing = null;
  if (selectedStop && !stopCalled(selectedStop)) selectedStop = null;
  if (!editing || insertAfter >= routeCalled(editing).stops.length) insertAfter = null;

  byId("undo").disabled = !plan.canUndo;
  byId("track-editor").hidden = !tracks.isLaying();
  byId("choose-route").hidden = Boolean(editing) || tracks.isLaying();
  byId("route-editor").hidden = !editing;
  if (tracks.isLaying()) return tracks.draw();
  if (editing) drawRoute(routeCalled(editing));
  else drawChoice();
  drawCard();
}

function drawChoice() {
  const { routes } = network();
  byId("edit-routes").replaceChildren(...routes.map((route) => badge(route, () => edit(route.id))));
  byId("choose-hint").textContent = routes.length ? "Choose a route to change it. Drag any stop to move it."
    : "Press New route, then click the map to place its stops. For trams and trains, lay some track first.";
}

function drawRoute(route) {
  setUnlessTyping("route-name", route.name);
  const line = lineOf(editing), [shift] = route.shifts, isMixed = route.shifts.length > 1;
  setUnlessTyping("every", shift.every ?? line.shifts[0]?.every ?? "");
  setUnlessTyping("buses", shift.count ?? (line.vehicles || ""));
  byId("route-vehicle").replaceChildren(...vehiclesFor(route).map(({ id, name }) =>
    Object.assign(document.createElement("option"), { value: id, textContent: name, selected: id === shift.vehicle })));
  byId("route-colors").replaceChildren(...COLORS.map((color, i) => {
    const button = smallButton("", () => changeRoute((r) => { r.color = color; }));
    button.style.background = color;
    button.setAttribute("aria-label", `Colour ${i + 1}`);
    button.setAttribute("aria-pressed", color === route.color);
    return button;
  }));
  for (const button of document.querySelectorAll("#route-shape button")) {
    button.setAttribute("aria-pressed", button.value === route.shape);
  }
  byId("show-stops").textContent = count(route.stops.length, "stop");
  byId("show-stops").setAttribute("aria-pressed", showing === "stops");
  byId("show-timetable").textContent = isMixed ? line.shifts.map(describeShift).join(", ") || count(route.shifts.length, "row") : `${clock(shift.start)} to ${clock(shift.end)}`;
  byId("show-timetable").setAttribute("aria-pressed", showing === "timetable");
  for (const field of document.querySelectorAll(".one-kind")) field.hidden = isMixed;
  const { vehicles } = modeOf(vehicleCalled(shift.vehicle)), words = vehicles[0].toUpperCase() + vehicles.slice(1);
  document.querySelector("label[for=buses]").textContent = words;
  byId("times-label").textContent = `${words} and times`;
  drawPartner(route);
  if (usesTracks(route)) {
    byId("edit-hint").textContent = lineOf(editing).problem || (route.stops.length < 2 ? "Click the stations it should stop at, in order."
      : "Click another station to go on to it. It can run through a station without stopping.");
  } else byId("edit-hint").textContent = route.stops.length === 0 ? "Click the map to place the first stop."
    : route.stops.length === 1 ? "Click where the next stop should be. The route will follow the roads."
    : insertAfter !== null ? `The next stop you click will go after ${stopCalled(route.stops[insertAfter]).name}.`
    : `Click the map to add a stop, or drag the route to send it another way.${route.partner ? ` ${routeCalled(route.partner).name} will follow.` : ""}`;
  drawEffect();
}

// A loop can have a partner that goes the other way round. The server keeps their stops the same.
function drawPartner(route) {
  byId("reverse-field").hidden = route.shape !== "loop" || route.stops.length < 3;
  if (!route.partner) return byId("reverse").replaceChildren(smallButton("Add a reverse loop", addPartner));
  const partner = routeCalled(route.partner);
  const separate = smallButton("Unlink", () => changeRoute((copy) => { copy.partner = null; }));
  separate.className = "link";
  separate.title = "Let each of them have its own stops";
  byId("reverse").replaceChildren(badge(partner, () => edit(partner.id)), separate);
}

function addPartner() {
  run(async () => {
    const id = newRouteId(), from = editing;
    await change((copy) => {
      const route = routeCalled(from, copy);
      route.partner = id;
      copy.routes.splice(copy.routes.indexOf(route) + 1, 0, {
        ...structuredClone(route), id, name: `${route.name} reverse`.slice(0, 30), color: leastUsedColor(), partner: from,
        stops: [route.stops[0], ...route.stops.slice(1).reverse()],
        detours: route.detours.map(({ start, end, points }) => ({ start: end, end: start, points: [...points].reverse() })).reverse(),
      });
    });
    showStatus(`Added ${routeCalled(id).name}. Its stops stay the same as this route's. Its buses and times are its own.`);
  });
}

const newRouteId = () => `r${Math.max(0, ...network().routes.map((route) => Number(route.id.slice(1)) || 0)) + 1}`;

function leastUsedColor() {
  const uses = (color) => network().routes.filter((route) => route.color === color).length;
  return COLORS.reduce((best, next) => (uses(next) < uses(best) ? next : best));
}

// What has changed since this route was opened.
function drawEffect() {
  const now = results.current();
  byId("effect").classList.toggle("out-of-date", results.isWorking());
  if (!before || !now || now === before) {
    byId("effect").textContent = "";
    return;
  }
  const difference = (name) => Math.round(now[name] - before[name]);
  const signed = (name, show) => `${difference(name) < 0 ? "−" : "+"}${show(Math.abs(difference(name)))}`;
  byId("effect").textContent = ["riders", "income", "cost"].every((name) => difference(name) === 0) ? ""
    : `So far: ${signed("riders", roughly)} journeys, ${signed("income", euros)} fares and ${signed("cost", euros)} costs a day.`;
}

// Leave a box alone while somebody is typing in it.
function setUnlessTyping(id, value) {
  const box = byId(id);
  if (document.activeElement === box && box.value !== box.dataset.saved) return;
  box.value = value;
  box.dataset.saved = box.value;
}

// ---------------------------------------------------------------- the card: one stop, or all of them

function drawCard() {
  if (isOpen("locations")) return hideCard();
  if (showing === "stops") return drawStopList(routeCalled(editing));
  if (showing === "timetable") return redraw(byId("card"), drawTimetable);
  if (!selectedStop) return hideCard();
  redraw(byId("card"), drawStop);
}

function drawStop() {
  const stop = stopCalled(selectedStop), route = editing && routeCalled(editing);
  const position = route ? route.stops.indexOf(stop.id) : -1;

  const name = inputBox({ id: "stop-name", maxLength: 60, value: stop.name }, (text, input) => {
    const wanted = text.trim() || stop.name;
    input.value = wanted;
    run(() => change((copy) => { stopCalled(stop.id, copy).name = wanted; }));
  });
  name.setAttribute("aria-label", "Name of the stop");
  const list = document.createElement("div");
  list.className = "badges";
  list.append(...routesAt(stop.id).map((other) => badge(other)));

  const buttons = document.createElement("div");
  buttons.className = "row";
  if (position >= 0) {
    buttons.append(binButton("Take this stop off the route", () => removeStop(position), "Take off route"));
    if (position === 0 && route.stops.length > 2 && route.shape !== "loop") {
      buttons.append(smallButton("Finish as a loop", () => changeRoute((r) => { r.shape = "loop"; })));
    }
    if (position < route.stops.length - 1) {
      buttons.append(smallButton("Add a stop after it", () => {
        insertAfter = position;
        selectStop(null);
      }));
    }
  }
  const hint = Object.assign(document.createElement("p"), {
    className: "hint", textContent: "Drag it on the map to move it for every route. Drop it on another stop to join them.",
  });
  showCard("Stop", [name, list, buttons, hint], () => selectStop(null));
}

function drawTimetable() {
  const route = routeCalled(editing);
  showCard(badge(route), timetable(route, changeRoute), () => {
    showing = null;
    draw();
  });
  byId("card").classList.add("wide");
}

function drawStopList(route) {
  const list = document.createElement("ol");
  list.id = "stop-list";
  list.append(...route.stops.map((id, i) => {
    const item = document.createElement("li");
    const name = smallButton(stopCalled(id).name, () => selectStop(id));
    const remove = binButton(`Take ${name.textContent} off this route`, () => removeStop(i));
    item.append(name, ...routesAt(id).filter((other) => other.id !== editing).map((other) => badge(other)), remove);
    return item;
  }));
  showCard(badge(route), route.stops.length ? [list] : [textSpan("No stops yet.")], () => {
    showing = null;
    draw();
  });
}

function removeStop(position) {
  insertAfter = null;
  changeRoute((route) => {
    route.stops = route.stops.filter((_, i) => i !== position).filter((id, i, all) => id !== all[i - 1]);
  });
}

// ---------------------------------------------------------------- the bar

byId("undo").addEventListener("click", undo);
document.addEventListener("keydown", (event) => {
  const typing = event.target.closest?.("input");
  if (isEditing() && !typing && (event.ctrlKey || event.metaKey) && event.key === "z") {
    event.preventDefault();
    undo();
  }
});
byId("done").addEventListener("click", () => edit(null));
byId("lay-tracks").addEventListener("click", () => {
  selectedStop = null;
  if (isOpen("locations")) update({ drawer: null });
  tracks.start();
  draw();
});
byId("tracks-done").addEventListener("click", () => edit(null));
for (const [button, about] of [["show-stops", "stops"], ["show-timetable", "timetable"]]) byId(button).addEventListener("click", () => {
  showing = showing === about ? null : about;
  selectedStop = null;
  if (isOpen("locations")) update({ drawer: null });
  else draw();
  whenSelected();
});

// With no tracks there is nothing to choose, so go straight to a bus route.
byId("new-route").addEventListener("click", () => {
  if (!network().tracks.length) return addRoute("bus");
  byId("route-kinds").hidden = !byId("route-kinds").hidden;
});
for (const button of document.querySelectorAll("#route-kinds button")) button.addEventListener("click", () => addRoute(button.value));

const addRoute = (mode) => run(async () => {
  const { routes } = network(), vehicle = vehicleOf(mode);
  const id = newRouteId();
  const names = new Set(routes.map(({ name }) => name));
  const called = (number) => (mode === "bus" ? String(number) : `${modeOf({ mode }).label} ${number}`);
  let number = 1;
  while (names.has(called(number))) number += 1;
  await change((copy) => {
    if (!vehicleCalled(vehicle.id, copy)) copy.garage.push(vehicle);        // plans from before there were trains
    copy.routes.push({
      id, name: called(number), color: leastUsedColor(), shape: "there_and_back", stops: [], detours: [], partner: null,
      shifts: [{ vehicle: vehicle.id, start: 360, end: 1380, count: null, every: mode === "bus" ? 15 : 10 }],
    });
  });
  edit(id);
});
byId("delete-route").addEventListener("click", () => run(async () => {
  const deleted = editing;
  await change((copy) => { copy.routes = copy.routes.filter(({ id }) => id !== deleted); });
  showStatus("Route deleted. Press Undo to bring it back.");
}));

byId("route-name").addEventListener("change", ({ target }) => {
  const name = target.value.trim();
  if (name) changeRoute((route) => { route.name = name; });
  else target.value = routeCalled(editing).name;
});
byId("route-vehicle").addEventListener("change", ({ target }) => {
  const { value } = target;
  changeRoute((route) => { route.shifts[0].vehicle = value; });
});
for (const button of document.querySelectorAll("#route-shape button")) {
  button.addEventListener("click", () => changeRoute((route) => { route.shape = button.value; }));
}
// Either can be set, and the server works out the other.
for (const [box, one, other] of [["buses", "count", "every"], ["every", "every", "count"]]) {
  byId(box).addEventListener("change", ({ target }) => {
    const wanted = Math.min(240, Math.max(1, Math.round(Number(target.value)) || 1));
    target.value = wanted;
    changeRoute((route) => Object.assign(route.shifts[0], { [one]: wanted, [other]: null }));
  });
}

// ---------------------------------------------------------------- the map

// Something was clicked in Edit mode. `what` is null for empty ground.
export function click(what, point) {
  if (!editing) {
    if (what?.layer === "routes") return edit(what.route);
    return selectStop(what?.layer === "network-stops" ? what.id : null);
  }
  if (what?.layer === "detours") {
    return changeRoute((route) => { route.detours[what.detour].points.splice(what.number, 1); });
  }
  if (what?.layer === "network-stops" && routeCalled(editing).stops.includes(what.id)) {
    return selectStop(what.id);
  }
  run(() => editing && addStop(what, point));
}

export function drop(what, point) {
  if (what.layer === "network-stops") run(() => dropStop(what.id, point));
  if (what.layer === "route-legs") changeRoute((route) => bend(route, what, point));
  if (what.layer === "detours") {
    changeRoute((route) => { route.detours[what.detour].points[what.number] = [point.lat, point.lon]; });
  }
}

async function addStop(what, point) {
  const { stops } = routeCalled(editing);
  if (usesTracks(routeCalled(editing)) && !(what?.layer === "network-stops" && stopCalled(what.id).station)) {
    return showStatus("Trams and trains only stop at stations. To add one, press Done and then Tracks.");
  }
  // Clicking a stop uses that stop. Anywhere else, the server finds one close by or makes a new one.
  const stop = what?.layer === "network-stops" ? stopCalled(what.id) : await api.findStop(plan.locationId, plan.id, point);
  if (stops.includes(stop.id)) {
    return showStatus(`This route already calls at ${stop.name}.`);
  }
  selectedStop = null;
  // Clicking part way along the route adds the stop there.
  const position = what?.layer === "route-legs" ? what.leg : insertAfter;
  const place = position === null ? stops.length : position + 1;
  // Carry on from the new stop, unless it was the last one.
  if (insertAfter !== null) insertAfter = place < stops.length ? place : null;
  await change((copy) => {
    if (!stopCalled(stop.id, copy)) copy.stops.push(stop);
    routeCalled(editing, copy).stops.splice(place, 0, stop.id);
  });
}

async function dropStop(id, point) {
  if (!stopCalled(id)) return;              // deleted by a change that was still being saved
  await moveStop(id, point);
  if (!stopCalled(id)) showStatus("The two stops are now one, shared by all their routes.");
}

// Make one leg of the route pass through a point.
function bend(route, { start, end }, point) {
  let detour = route.detours.find((d) => d.start === start && d.end === end);
  if (!detour) {
    detour = { start, end, points: [] };
    route.detours.push(detour);
  }
  // Keep several points in order, by how far they are from the stop the leg starts at.
  const from = stopCalled(start);
  const squeeze = Math.cos(from.lat * Math.PI / 180);
  const away = ([lat, lon]) => Math.hypot(lat - from.lat, (lon - from.lon) * squeeze);
  detour.points.push([point.lat, point.lon]);
  detour.points.sort((a, b) => away(a) - away(b));
}

// ----------------------------------------------------------------

onPlanChange(() => {
  if (!plan.answer) {
    editing = selectedStop = before = null;
    tracks.stop();
  }
  draw();
});
results.onResults(draw);
onScreenChange((now, last) => {
  if (now.mode !== last.mode && now.mode !== "edit") {
    editing = selectedStop = null;
    tracks.stop();
  }
  draw();
});
