// Who uses the network: the figures in the Routes tab, and what they look like on the map.

import * as api from "./api.js";
import * as drawing from "./results-map.js";
import { byId, roughly, showStatus, textSpan } from "./ui.js";

let latest = 0;             // counts requests, so that a slow old answer is ignored
let results = null;         // null until they have been worked out for the current network
let location = null, locationId, networkId;
let view = "routes";        // "routes", "walking" or "passengers"
let whenReady = () => {};   // called when new results arrive, so the route list can show them

export const forRoute = (id) => results?.lines[id];
export const onResults = (action) => { whenReady = action; };

export function setLocation(id, opened) {
  location = opened;
  locationId = id;
  forget();
}

export function forget() {
  latest += 1;
  results = null;
  drawing.clear();
  byId("results").hidden = true;
}

// Work out the passengers again. The old figures stay, faded, until the new ones arrive.
export async function refresh(id) {
  networkId = id;
  const number = ++latest;
  byId("results").classList.add("out-of-date");
  try {
    const answer = await api.getPassengers(locationId, networkId);
    if (number !== latest) return;
    results = answer;
    draw();
    whenReady();
  } catch (error) {
    if (number === latest) showStatus(error.message, "warning");
  }
}

function draw() {
  const { riders, share, cost, cost_each, easy_walk_percent, too_far_percent, vehicles_each } = results;
  byId("results").hidden = false;
  byId("results").classList.remove("out-of-date");
  byId("riders").textContent = roughly(riders);
  byId("riders-share").textContent = `journeys on a typical weekday, ${share}% of the trips that could switch`;
  fill("result-figures", [
    [`Residents within a ${results.easy_walk_min}-minute walk of a stop`, `${Math.round(easy_walk_percent)}%`],
    [`Residents more than ${results.longest_walk_min} minutes away`, `${Math.round(too_far_percent)}%`],
    ...(riders < 1 ? [] : [
      ["Average walk, both ends", minutes(results.walk_min)],
      ["Average wait", minutes(results.wait_min)],
      ["Average ride", minutes(results.ride_min)],
      ["Journeys with a change", `${Math.round(Math.max(0, vehicles_each - 1) * 100)}%`],
    ]),
    ["Running cost for one day", euros(cost)],
    ...(cost_each === null ? [] : [["Cost for each journey", euros(cost_each, 2)]]),
  ]);
  fill("riders-by-purpose", results.by_purpose.map(({ label, people }) => [label, roughly(people)]));
  fill("far-areas", results.far_areas.map(({ label, people }) => [label, roughly(people)]));
  byId("far-areas-block").hidden = results.far_areas.length === 0;
  byId("result-warnings").replaceChildren(...results.warnings.map((text) =>
    Object.assign(document.createElement("p"), { className: "warning", textContent: text })));
  drawHours();
  byId("can-drive").value = results.can_drive;
  showCanDrive();
  drawView();
}

const minutes = (value) => `${Math.round(value)} min`;
export const euros = (value, decimals = 0) => `€${value.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}`;

function fill(id, rows) {
  byId(id).replaceChildren(...rows.map(([label, value]) => {
    const row = document.createElement("li");
    row.append(textSpan(label), textSpan(value));
    return row;
  }));
}

function drawHours() {
  const busiest = Math.max(...results.by_hour, 1);
  byId("rider-hours").replaceChildren(...results.by_hour.map((riders, hour) => {
    const bar = document.createElement("div");
    bar.title = `${hour}:00 to ${hour + 1}:00, ${roughly(riders)} journeys`;
    bar.append(Object.assign(document.createElement("i"), { style: `height: ${100 * riders / busiest}%` }));
    return bar;
  }));
}

// ---------------------------------------------------------------- what the map shows

for (const button of document.querySelectorAll("#result-view button")) {
  button.addEventListener("click", () => {
    view = button.value;
    drawView();
  });
}

function drawView() {
  for (const button of document.querySelectorAll("#result-view button")) {
    button.setAttribute("aria-pressed", button.value === view);
  }
  const key = byId("result-key");
  key.replaceChildren();
  if (view === "walking") {
    key.append("Walk from home to the nearest stop",
      ...drawing.showWalking(location, results).map(({ color, label }) => {
        const row = document.createElement("div");
        const swatch = textSpan("");
        swatch.className = "swatch";
        swatch.style.background = swatch.style.borderColor = color;
        row.append(swatch, label);
        return row;
      }));
  } else if (view === "passengers") {
    const busiest = drawing.showPassengers(results);
    key.append(busiest ? `Wider lines carry more people, up to ${roughly(busiest)} a day in one direction. Yellow circles show where they get on.`
      : "Nobody is using these routes yet.");
  } else {
    drawing.clear();
  }
  key.hidden = view === "routes";
}

// While a route is being changed, its own line matters more than any of this.
export function hideMap(hidden) {
  if (hidden) drawing.clear();
  else if (results) drawView();
}

// ---------------------------------------------------------------- how many people can drive

function showCanDrive() {
  byId("can-drive-text").textContent = `${byId("can-drive").value}%`;
}
byId("can-drive").addEventListener("input", showCanDrive);
byId("can-drive").addEventListener("change", async ({ target }) => {
  try {
    await api.changeDemand(locationId, { can_drive: Number(target.value) });
    await refresh(networkId);
  } catch (error) {
    showStatus(error.message, "warning");
  }
});
