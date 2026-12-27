// Watch mode: look at the network without any risk of changing it.

import * as api from "./api.js";
import { hideCard, showCard } from "./card.js";
import { lineOf, network, onPlanChange, plan, routeCalled, routesAt, stopCalled, vehicleCalled } from "./plan.js";
import * as live from "./live.js";
import * as liveMap from "./live-map.js";
import * as results from "./results.js";
import { isEditing, isOpen, onScreenChange, update } from "./screen.js";
import { badge, byId, clock, euros, figures, km, roughly, smallButton, textSpan, vehicles } from "./ui.js";

let selected = null;        // { kind: "route", "stop" or "vehicle", id }

export const chosen = (kind) => (selected?.kind === kind ? selected.id : null);
let whenSelected = () => {};
export const onSelect = (action) => { whenSelected = action; };

function select(choice) {
  selected = choice;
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
live.onTick(() => {
  if (isEditing() || !plan.answer) return;
  drawHeadline();
  if (selected?.kind === "vehicle" && !live.whereIs(selected.id)) return select(null);     // it has finished
  const list = document.querySelector("#card [data-live]");
  if (list) list.replaceChildren(...figures(liveRows()).children);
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

function drawHeadline() {
  const today = live.getToday();
  byId("headline").replaceChildren(...(!network().routes.length ? ["There are no routes yet. Press Edit to draw one."]
    : !today ? ["Getting the day ready…"]
    : ["Today: ", strong(today.journeys.toLocaleString()), today.journeys === 1 ? " journey, " : " journeys, ", strong(euros(today.income)), " in fares, ", strong(euros(today.cost)), " spent",
      ...(today.turned_away ? [", ", strong(today.turned_away.toLocaleString()), " couldn't fit on"] : [])]));
}

const strong = (text) => Object.assign(document.createElement("strong"), { textContent: text });

function drawRoute(route) {
  const line = lineOf(route.id), use = results.forRoute(route.id), vehicle = vehicleCalled(route.vehicle);
  const edit = smallButton("Edit this route", () => whenEditing(route.id));
  if (route.stops.length < 2) {
    return showCard(badge(route), [textSpan("This route isn't finished."), edit], () => select(null));
  }
  const rows = [
    ["Vehicle", vehicle.name],
    ...(route.periods.length ? line.spells.map(({ start, end, every, vehicles: buses }) =>
      [`${clock(start)}–${clock(end)}`, `${vehicles(plan.answer.modes, vehicle, buses)}, every ${every} min`])
      : [["Runs", `every ${route.every} min, ${clock(route.first)} to ${clock(route.last)}`]]),
    ["Length", km(line.metres_out)],
    ["Round trip with breaks", `${Math.round(line.round_trip_min)} min`],
    ["Vehicles needed", vehicles(plan.answer.modes, vehicle, line.vehicles)],
    ...(use ? [
      ["Expected passengers a day", roughly(use.boardings)],
      ["Usually fullest", `${use.fullest} of ${use.capacity} people${use.fullest_hour === null ? "" : ` at ${clock(use.fullest_hour * 60)}`}`],
      ["Fares a day", euros(use.income)],
      ["Running cost a day", euros(use.cost)],
    ] : []),
  ];
  const now = liveFigures(() => [
    ["On the road now", String(live.allVehicles().filter(({ hop }) => hop.route === route.id).length)],
    ["Passengers today", (live.getToday()?.by_route[route.id] ?? 0).toLocaleString()],
  ]);
  showCard(badge(route), [now, figures(rows), edit], () => select(null));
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
