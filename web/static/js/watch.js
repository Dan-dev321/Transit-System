// Watch mode: look at the network without any risk of changing it.

import * as api from "./api.js";
import { hideCard, showCard } from "./card.js";
import { lineOf, network, onPlanChange, plan, routeCalled, routesAt, stopCalled, vehicleCalled } from "./plan.js";
import * as live from "./live.js";
import * as liveMap from "./live-map.js";
import * as results from "./results.js";
import { isEditing, isOpen, onScreenChange, update } from "./screen.js";
import { symbol } from "./symbols.js";
import { describeShift } from "./timetable.js";
import {
  badge, balance, byId, clock, count, euros, figures, hourBars, km, roughly, smallButton, textSpan, tiles, vehicles,
} from "./ui.js";

let selected = null;        // { kind: "route", "stop" or "vehicle", id }

export const chosen = (kind) => (selected?.kind === kind ? selected.id : null);
let whenSelected = () => {};
export const onSelect = (action) => { whenSelected = action; };

function select(choice) {
  selected = choice;
  byId("card").scrollTop = 0;
  liveMap.select(choice?.kind === "vehicle" ? choice.id : null);
  if (!liveMap.isFollowing(choice?.id)) liveMap.follow(null);
  if (choice && isOpen("locations")) update({ drawer: null });      // the card goes where that drawer is
  else draw();
  whenSelected();
}

// Something was clicked on the map in Watch mode.
export function click(what, vehicle) {
  if (vehicle !== null) select({ kind: "vehicle", id: vehicle });
  else if (what?.layer === "network-stops") select({ kind: "stop", id: what.id });
  else if (what?.layer === "routes") select({ kind: "route", id: what.route });
  else select(null);
}

function draw() {
  if (isEditing() || !plan.answer) return;
  if (selected?.kind === "route" && !routeCalled(selected.id)) selected = null;
  if (selected?.kind === "stop" && !stopCalled(selected.id)) selected = null;
  if (selected?.kind === "vehicle" && !live.whereIs(selected.id)) selected = null;
  liveRows = () => [];
  drawBar();
  if (!selected || isOpen("locations")) hideCard();
  else if (selected.kind === "route") drawRoute(routeCalled(selected.id));
  else if (selected.kind === "stop") drawStop(stopCalled(selected.id));
  else drawVehicle(selected.id);
}

// The parts of the bar and the card that change as the world runs.
let liveRows = () => [];        // figures for the card
let liveWords = () => "";       // and a sentence
live.onTick(() => {
  if (isEditing() || !plan.answer) return;
  drawHeadline();
  if (selected?.kind === "vehicle" && !live.whereIs(selected.id)) return select(null);     // it has finished
  const list = document.querySelector("#card [data-live]");
  if (list) list.replaceChildren(...figures(liveRows()).children);
  const words = document.querySelector("#card [data-words]");
  if (words) words.textContent = liveWords();
  lookCloser();
});

// Who is waiting for what, and where people get off. Only the server knows this, so it is
// fetched about once a second while the card is open.
let looked = 0;
let lastAnswer = null;
async function lookCloser() {
  const list = document.querySelector("#card [data-look]");
  if (!list || !selected || Date.now() - looked < 1000) return;
  looked = Date.now();
  const { kind, id } = selected;
  try {
    const answer = await api.lookAt(plan.locationId, plan.id, { [kind]: id });
    if (!list.isConnected || selected?.id !== id) return;
    lastAnswer = answer;
    list.replaceChildren(...(kind === "stop" ? stopDetails(answer) : vehicleDetails(answer)));
  } catch { /* the next try will probably work */ }
}

function closerLook() {
  looked = 0;
  lastAnswer = null;
  const list = document.createElement("div");
  list.dataset.look = "";
  list.setAttribute("aria-live", "off");
  return list;
}

const heading = (text) => Object.assign(document.createElement("h3"), { textContent: text });
const stopName = (id) => stopCalled(id)?.name ?? "A stop that has gone";

function stopDetails({ going_to = [], departures = [] }) {
  const row = (routes, text, value) => {
    const item = document.createElement("li");
    const label = document.createElement("span");
    label.className = "with-badges";
    label.append(...routes.map((id) => routeCalled(id)).filter(Boolean).map((route) => badge(route)), text);
    item.append(label, textSpan(value));
    return item;
  };
  const list = (rows) => {
    const element = document.createElement("ul");
    element.className = "figures";
    element.append(...rows);
    return element;
  };
  return [
    ...(going_to.length ? [heading("Waiting for, and going to"),
      list(going_to.map(({ stop, routes, people }) => row(routes, stopName(stop), String(people))))] : []),
    ...(departures.length ? [heading("Next to leave"),
      list(departures.slice(0, 5).map(({ route, towards, time }) => row([route], stopName(towards), live.timeOfDay(time))))] : []),
  ];
}

function vehicleDetails({ getting_off = [] }) {
  return getting_off.length ? [heading("Getting off at"), figures(getting_off.map(({ stop, people }) => [stopName(stop), String(people)]))] : [];
}

function liveFigures(rows) {
  liveRows = rows;
  const list = figures(rows());
  list.dataset.live = "";
  list.setAttribute("aria-live", "off");        // it would never stop being read out
  return list;
}

function drawBar() {
  const { routes } = network();
  byId("watch-routes").replaceChildren(...routes.map((route) => {
    const button = badge(route, () => select({ kind: "route", id: route.id }));
    button.setAttribute("aria-pressed", selected?.id === route.id);
    return button;
  }));
  drawHeadline();
}

// The bar only needs words when there is nothing else to look at.
function drawHeadline() {
  const text = network().routes.length ? "" : "There are no routes yet. Press Edit, the pencil, to draw one.";
  if (byId("headline").textContent !== text) byId("headline").textContent = text;
}

let showsFigures = false;       // whether "All the figures" is open, so that it stays that way

function drawRoute(route) {
  const line = lineOf(route.id), use = results.forRoute(route.id), vehicle = vehicleCalled(route.shifts[0].vehicle);
  const edit = smallButton("Edit this route", () => whenEditing(route.id));
  edit.prepend(symbol("pencil"));
  if (route.stops.length < 2) {
    return showCard(badge(route), [textSpan("This route isn't finished."), edit], () => select(null));
  }
  if (line.problem) {
    return showCard(badge(route), [Object.assign(document.createElement("p"), { className: "warning", textContent: line.problem }), edit], () => select(null));
  }
  const now = Object.assign(document.createElement("p"), { className: "hint" });
  now.setAttribute("aria-live", "off");
  liveWords = () => {
    const out = live.allVehicles().filter(({ hop }) => hop.route === route.id).length;
    return `Now: ${vehicles(plan.answer.modes, vehicle, out)} out, ${count(live.getToday()?.by_route[route.id] ?? 0, "passenger")} so far today.`;
  };
  now.dataset.words = "";
  now.textContent = liveWords();

  const summary = [heading("On a typical day")];
  if (use) {
    const profit = use.income - use.cost, box = document.createElement("div");
    box.className = "tiles";
    box.append(...tiles([[roughly(use.boardings), "passengers"],
      [use.wait_min === null ? "–" : `${use.wait_min} min`, "usual wait"], [balance(profit), profit < 0 ? "loss" : "profit"]]));
    summary.push(box, heading(`How full the fullest ${vehicles(plan.answer.modes, vehicle, 1).slice(2)} is`),
      hourBars(use.fullness, { color: route.color, full: 100, describe: (percent) => `${percent}% full` }));
  }
  showCard(badge(route), [now, ...summary, heading("What runs"), whatRuns(line), edit, allFigures(line, use)], () => select(null));
}

const ALL_DAY = 14 * 60;        // running for at least this many minutes

function whatRuns(line) {
  const list = figures(line.shifts.map((shift) => [describeShift(shift),
    `${shift.end - shift.start >= ALL_DAY ? "All day" : `${clock(shift.start)} to ${clock(shift.end)}`}, every ${shift.every} min`]));
  list.classList.add("runs");
  return list;
}

// For people who like numbers.
function allFigures(line, use) {
  const [usual] = line.kinds, isMixed = line.kinds.length > 1, nameOf = ({ vehicle }) => vehicleCalled(vehicle).name;
  const metres = line.metres_out + line.metres_back, km_a_day = line.km_per_day;
  const each = (total, amount, decimals = 2) => (amount > 0 ? euros(total / amount, decimals) : "–");
  const part = (name, rows) => [heading(name), figures(rows)];
  const box = document.createElement("details");
  box.className = "group";
  box.open = showsFigures;
  box.addEventListener("toggle", () => { showsFigures = box.open; });
  const summary = document.createElement("summary");
  summary.append(textSpan("All the figures"));
  const inside = document.createElement("div");
  inside.append(
    ...part("The route", [
      ["Stops", String(line.legs.length + (line.metres_back ? 1 : 0))],
      ["Length, one way", km(line.metres_out)],
      ["Average speed with stops", `${Math.round(metres / 1000 / ((usual.minutes_out + usual.minutes_back) / 60))} km/h`],
      ...line.kinds.map((kind) => [isMixed ? `Round trip by ${nameOf(kind)}` : "Round trip with breaks", `${Math.round(kind.round_trip_min)} min`]),
      ["Vehicles needed", String(line.vehicles)],
      ["Departures a day", String(line.departures)],
      ["Distance a day", `${Math.round(km_a_day).toLocaleString()} km`],
    ]),
    ...(use ? [
      ...part("Passengers", [
        ["Usually fullest", use.fullest_hour === null ? "–" : `${use.fullest} of ${use.capacity}, at ${clock(use.fullest_hour * 60)}`],
        ...(isMixed ? use.kinds.map((kind) => [`On the ${nameOf(kind)}`, roughly(kind.boardings)]) : []),
        ["For each departure", line.departures ? (use.boardings / line.departures).toFixed(1) : "–"],
        ["For each kilometre", km_a_day ? (use.boardings / km_a_day).toFixed(1) : "–"],
      ]),
      ...part("Money for one day", [
        ["Fares", euros(use.income)],
        ["Drivers and staff", euros(use.costs.drivers)],
        ["Fuel or electricity", euros(use.costs.fuel)],
        ["Repairs and tyres", euros(use.costs.repairs)],
        ["Owning the vehicles", euros(use.costs.vehicles)],
        ...(isMixed ? use.kinds.map((kind) => [`Cost of the ${nameOf(kind)}`, euros(kind.cost)]) : []),
        ["All costs", euros(use.cost)],
        ["Cost for each passenger", each(use.cost, use.boardings)],
        ["Cost for each kilometre", each(use.cost, km_a_day)],
        ["Share of costs paid by fares", use.cost ? `${Math.round(100 * use.income / use.cost)}%` : "–"],
      ])] : []),
  );
  box.append(summary, inside);
  return box;
}

function drawStop(stop) {
  const boardings = results.current()?.stops[stop.id];
  const list = document.createElement("div");
  list.className = "badges";
  list.append(...routesAt(stop.id).map((route) => badge(route, () => select({ kind: "route", id: route.id }))));
  const now = liveFigures(() => [
    ["Waiting now", (lastAnswer?.waiting ?? live.waitingAt(stop.id)).toLocaleString()],
    ["Couldn't fit on today", (live.getToday()?.turned_away_at[stop.id] ?? 0).toLocaleString()],
  ]);
  showCard(stop.name, [list, now, closerLook(), ...(boardings === undefined ? [] : [figures([["Expected to get on a day", roughly(boardings)]])])],
    () => select(null));
}

function drawVehicle(id) {
  const { hop } = live.whereIs(id);
  const follow = smallButton("Follow it", () => {
    liveMap.follow(liveMap.isFollowing(id) ? null : id);
    follow.textContent = liveMap.isFollowing(id) ? "Stop following" : "Follow it";
  });
  const rows = liveFigures(() => {
    const place = live.whereIs(id);
    if (!place) return [];
    follow.textContent = liveMap.isFollowing(id) ? "Stop following" : "Follow it";      // dragging the map also stops it
    const { capacity, late, to } = place.hop, minutes = Math.round(late / 60);
    return [
      ["Vehicle", place.hop.kind],
      ["On board", `${place.on} of ${capacity}`],
      [place.isStopped ? "At" : "Next stop", stopName(to)],
      place.restsUntil ? ["On a break until", live.timeOfDay(place.restsUntil)] : ["Running", minutes < 1 ? "on time" : `${minutes} min late`],
    ];
  });
  showCard(badge(hop), [rows, closerLook(), follow], () => select(null));
}

let whenEditing = () => {};
export const onEditRoute = (action) => { whenEditing = action; };

onPlanChange(draw);
results.onResults(draw);
onScreenChange((now, before) => {
  if (now.mode !== before.mode) {
    selected = null;
    liveMap.select(null);
    liveMap.follow(null);
  }
  draw();
});
