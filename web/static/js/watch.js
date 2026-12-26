// Watch mode: look at the network without any risk of changing it.

import { hideCard, showCard } from "./card.js";
import { lineOf, network, onPlanChange, plan, routeCalled, routesAt, stopCalled, vehicleCalled } from "./plan.js";
import * as results from "./results.js";
import { isEditing, isOpen, onScreenChange, update } from "./screen.js";
import { badge, byId, clock, euros, figures, km, roughly, smallButton, textSpan, vehicles } from "./ui.js";

let selected = null;        // { kind: "route" or "stop", id }

export const chosen = (kind) => (selected?.kind === kind ? selected.id : null);
let whenSelected = () => {};
export const onSelect = (action) => { whenSelected = action; };

function select(choice) {
  selected = choice;
  if (choice && isOpen("locations")) update({ drawer: null });      // the card goes where that drawer is
  else draw();
  whenSelected();
}

// Something was clicked on the map in Watch mode.
export function click(what) {
  if (what?.layer === "network-stops") select({ kind: "stop", id: what.id });
  else if (what?.layer === "routes") select({ kind: "route", id: what.route });
  else select(null);
}

function draw() {
  if (isEditing() || !plan.answer) return;
  if (selected?.kind === "route" && !routeCalled(selected.id)) selected = null;
  if (selected?.kind === "stop" && !stopCalled(selected.id)) selected = null;
  drawBar();
  if (!selected || isOpen("locations")) hideCard();
  else if (selected.kind === "route") drawRoute(routeCalled(selected.id));
  else drawStop(stopCalled(selected.id));
}

function drawBar() {
  const { routes } = network();
  byId("watch-routes").replaceChildren(...routes.map((route) => {
    const button = badge(route, () => select({ kind: "route", id: route.id }));
    button.setAttribute("aria-pressed", selected?.id === route.id);
    return button;
  }));
  const now = results.current();
  byId("headline").classList.toggle("out-of-date", results.isWorking());
  byId("headline").replaceChildren(...(!routes.length ? ["There are no routes yet. Press Edit to draw one."]
    : !now ? ["Counting passengers…"]
    : [strong(roughly(now.riders)), " journeys a day, ", strong(euros(now.income)), " in fares, ", strong(euros(now.cost)), " to run"]));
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
    ["Runs", `every ${route.every} min, ${clock(route.first)} to ${clock(route.last)}`],
    ["Length", km(line.metres_out)],
    ["Round trip with breaks", `${Math.round(line.round_trip_min)} min`],
    ["Vehicles needed", vehicles(plan.answer.modes, vehicle, line.vehicles)],
    ...(use ? [
      ["Passengers a day", roughly(use.boardings)],
      ["Fullest", `${use.fullest} of ${use.capacity} people${use.fullest_hour === null ? "" : ` at ${clock(use.fullest_hour * 60)}`}`],
      ["Fares a day", euros(use.income)],
      ["Running cost a day", euros(use.cost)],
    ] : []),
  ];
  showCard(badge(route), [figures(rows), edit], () => select(null));
}

function drawStop(stop) {
  const boardings = results.current()?.stops[stop.id];
  const list = document.createElement("div");
  list.className = "badges";
  list.append(...routesAt(stop.id).map((route) => badge(route, () => select({ kind: "route", id: route.id }))));
  showCard(stop.name, [list, ...(boardings === undefined ? [] : [figures([["People getting on a day", roughly(boardings)]])])],
    () => select(null));
}

let whenEditing = () => {};
export const onEditRoute = (action) => { whenEditing = action; };

onPlanChange(draw);
results.onResults(draw);
onScreenChange((now, before) => {
  if (now.mode !== before.mode) selected = null;
  draw();
});
