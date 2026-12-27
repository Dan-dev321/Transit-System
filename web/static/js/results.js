// Who uses the network: the Results drawer, and what it shows on the map.

import * as api from "./api.js";
import { network, onPlanChange, plan } from "./plan.js";
import * as drawing from "./results-map.js";
import * as live from "./live.js";
import { isOpen, onScreenChange } from "./screen.js";
import { badge, balance, byId, count, euros, figures, hourBars, millions, roughly, showStatus, textSpan, tiles } from "./ui.js";

let latest = 0;             // counts requests, so that a slow old answer is ignored
let working = false;
let results = null;         // null until they have been worked out for this plan
let resultsFor = null;      // the plan they belong to
let location = null;
let view = "routes";        // "routes", "walking" or "passengers"
const listeners = [];

export const current = () => results;
export const isWorking = () => working;
export const forRoute = (id) => results?.lines[id];
export const onResults = (action) => listeners.push(action);
export const setLocation = (opened) => { location = opened; };

// Work out the passengers again. The old figures stay, faded, until the new ones arrive.
async function refresh() {
  const number = ++latest;
  const planName = `${plan.locationId}/${plan.id}`;
  if (!plan.answer || resultsFor !== planName) results = null;
  working = Boolean(plan.answer);
  draw();
  if (!plan.answer) return;
  try {
    const answer = await api.getPassengers(plan.locationId, plan.id);
    if (number !== latest) return;
    results = answer;
    resultsFor = planName;
  } catch (error) {
    if (number === latest) showStatus(error.message, "warning");
  }
  if (number !== latest) return;
  working = false;
  draw();
  for (const listener of listeners) listener();
}

function draw() {
  byId("results").classList.toggle("out-of-date", working);
  drawView();
  if (!results || !isOpen("results")) return;
  const { riders, share, cost, income, cost_each, vehicles_each } = results;
  const profit = income - cost;
  byId("usual-tiles").replaceChildren(...tiles([
    [roughly(riders), "journeys"], [`${share}%`, "of trips that could switch"], [balance(profit), profit < 0 ? "loss" : "profit"]]));
  fill("money-figures", [
    ["Fares", euros(income)],
    ["Running costs", euros(cost)],
    ...(results.fixed_cost ? [["Of which stops and offices", euros(results.fixed_cost)]] : []),
    [profit < 0 ? "Loss" : "Profit", euros(Math.abs(profit))],
    ...(cost_each === null ? [] : [["Cost for each journey", euros(cost_each, 2)]]),
  ]);
  drawBuilding();
  fill("journey-figures", riders < 1 ? [["Nobody travels yet", ""]] : [
    ["Average walk, both ends", minutes(results.walk_min)],
    ["Average wait", minutes(results.wait_min)],
    ["Average ride", minutes(results.ride_min)],
    ["Journeys with a change", `${Math.round(Math.max(0, vehicles_each - 1) * 100)}%`],
  ]);
  fill("reach-figures", [
    [`Residents within a ${results.easy_walk_min}-minute walk of a stop`, `${Math.round(results.easy_walk_percent)}%`],
    [`Residents more than ${results.longest_walk_min} minutes away`, `${Math.round(results.too_far_percent)}%`],
  ]);
  fill("riders-by-purpose", results.by_purpose.map(({ label, people }) => [label, roughly(people)]));
  fill("far-areas", results.far_areas.map(({ label, people }) => [label, roughly(people)]));
  byId("far-areas-block").hidden = results.far_areas.length === 0;
  byId("result-warnings").replaceChildren(...results.warnings.map((text) =>
    Object.assign(document.createElement("p"), { className: "warning", textContent: text })));
  drawRoutes();
  drawHours();
}

// The one-off price of tracks and stations, apart from the daily costs.
function drawBuilding() {
  const { total, parts, ...built } = plan.answer.building_cost;
  byId("building-block").hidden = !total;
  if (!total) return;
  byId("building-total").replaceChildren(...tiles([[millions(total), "for tracks and stations, paid once"]]));
  fill("building-figures", [
    [`${built.km.street.toFixed(1)} km of track along streets`, millions(parts.street)],
    [`${built.km.open.toFixed(1)} km of track in the open`, millions(parts.open)],
    [`${built.km.tunnel.toFixed(1)} km of tunnel`, millions(parts.tunnel)],
    [count(built.stations, "station"), millions(parts.stations)],
    [count(built.underground_stations, "underground station"), millions(parts.underground_stations)],
  ].filter(([, price]) => price !== millions(0)));
}

// The real days come from the live world. Everything else in the drawer is a forecast.
function drawDays() {
  const today = live.getToday();
  if (!today || !isOpen("results")) return;
  const days = [...live.getDays(), today];
  byId("days-table").tBodies[0].replaceChildren(...days.map((day) => {
    const row = document.createElement("tr");
    const cells = [day === today ? "Today" : `${day.day} ${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][(day.day - 1) % 7]}`, day.journeys.toLocaleString(), euros(day.income), euros(day.cost), day.turned_away.toLocaleString()];
    if (day.kind) row.title = day.kind;
    for (const text of cells) row.insertCell().append(String(text));
    return row;
  }));
  byId("today-tiles").replaceChildren(...tiles([
    [today.journeys.toLocaleString(), today.journeys === 1 ? "journey" : "journeys"],
    [today.wait_min === null ? "–" : `${Math.round(today.wait_min)} min`, "average wait"],
    [today.turned_away.toLocaleString(), "times too full"]]));
  byId("today-notes").textContent = [
    today.gave_up ? `${count(today.gave_up, "person").replace("persons", "people")} gave up.` : "",
    today.cancelled ? `${count(today.cancelled, "departure")} didn't run, because no vehicle was back in time.` : "",
  ].join(" ");
}
live.onTick(drawDays);

let isSure = false;
byId("start-again").addEventListener("click", () => {
  if (isSure) live.startAgain();
  isSure = !isSure;
  byId("start-again").textContent = isSure ? "This clears every day so far. Press again to do it" : "Start again from day 1";
});

const minutes = (value) => `${Math.round(value)} min`;
const fill = (id, rows) => byId(id).replaceChildren(...figures(rows).children);

function drawRoutes() {
  const routes = network().routes.filter(({ id }) => results.lines[id]);
  byId("route-results-block").hidden = routes.length === 0;
  byId("route-results").tBodies[0].replaceChildren(...routes.map((route) => {
    const { boardings, income, cost } = results.lines[route.id];
    const row = document.createElement("tr");
    for (const content of [badge(route), roughly(boardings), euros(income), euros(cost)]) row.insertCell().append(content);
    return row;
  }));
}

function drawHours() {
  byId("rider-hours").replaceChildren(hourBars(results.by_hour, { color: "var(--sign-green)", describe: (riders) => `${roughly(riders)} journeys` }));
}

// ---------------------------------------------------------------- what the map shows

for (const button of document.querySelectorAll("#result-view button")) {
  button.addEventListener("click", () => {
    view = button.value;
    drawView();
  });
}

// The map only changes while the drawer is open, so that closing it brings the routes back.
function drawView() {
  const shown = results && isOpen("results") ? view : "routes";
  for (const button of document.querySelectorAll("#result-view button")) {
    button.setAttribute("aria-pressed", button.value === view);
  }
  const key = byId("result-key");
  key.hidden = shown === "routes";
  if (shown === "walking") {
    key.replaceChildren("Walk from home to the nearest stop",
      ...drawing.showWalking(location, results).map(({ color, label }) => {
        const row = document.createElement("div");
        const swatch = textSpan("");
        swatch.className = "swatch";
        swatch.style.background = swatch.style.borderColor = color;
        row.append(swatch, label);
        return row;
      }));
  } else if (shown === "passengers") {
    const busiest = drawing.showPassengers(results);
    key.replaceChildren(busiest ? `Wider lines carry more people, up to ${roughly(busiest)} a day in one direction. Yellow circles show where they get on.`
      : "Nobody is using these routes yet.");
  } else {
    drawing.clear();
  }
}

onPlanChange(refresh);
onScreenChange((now, before) => { if (now.drawer !== before.drawer) draw(); });
