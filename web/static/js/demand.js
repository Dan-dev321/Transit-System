// The People drawer: who lives here, and the trips they make. Its sliders for coming and
// going are on the Settings page with everything else that can be changed.

import * as api from "./api.js";
import * as drawing from "./demand-map.js";
import { reload, run } from "./plan.js";
import { isOpen, onScreenChange } from "./screen.js";
import { byId, roughly, showStatus, smallButton, textSpan } from "./ui.js";

const SLIDERS = [
  { id: "work_in", label: "Coming in to work or study" },
  { id: "visitors", label: "Visiting for the day" },
  { id: "leaving", label: "Residents leaving to work or study" },
];

let location, locationId, demand;
let view = "living";        // "living", "setting_off" or "arriving"
let hour = null;            // 0 to 23, or null for the whole day
let selected = null;        // number of the zone that was clicked
let latest = 0;             // counts requests, so that a slow old answer is ignored

// ---------------------------------------------------------------- loading

// Remember which location is open. Its demand is only worked out when it is needed.
export function setLocation(id, opened) {
  if (id !== locationId) selected = null;
  locationId = id;
  location = opened;
  forget();
}

// Forget the figures, because a setting that affects them was changed.
export function forget() {
  latest += 1;
  demand = null;
}

// Fetch the figures if they aren't here yet, and draw whichever parts are showing.
export async function load() {
  if (!demand) {
    const number = ++latest;
    const answer = await api.getDemand(locationId);
    if (number !== latest) return;
    demand = answer;
    drawing.setDemand(location, demand);
  }
  draw();
}

function draw() {
  drawSliders();
  if (!isOpen("people")) return;
  byId("demand-summary").textContent =
    `About ${roughly(demand.residents)} residents. With commuters and visitors, that makes ${roughly(demand.trips)} trips on a typical weekday.`;
  byId("demand-warnings").replaceChildren(...demand.warnings.map((text) => {
    const warning = document.createElement("p");
    warning.className = "warning";
    warning.textContent = text;
    return warning;
  }));
  drawTables();
  drawView();
  showZone();
}

onScreenChange((now, before) => {
  if (now.drawer === "people" && before.drawer !== "people") load().catch((error) => showStatus(error.message, "warning"));
});

// ---------------------------------------------------------------- what the map shows

for (const button of document.querySelectorAll("#demand-view button")) {
  button.addEventListener("click", () => {
    view = button.value;
    drawView();
    showZone();
  });
}

byId("all-day").addEventListener("click", () => chooseHour(null));

function chooseHour(chosen) {
  hour = chosen;
  if (view === "living") view = "setting_off";
  drawView();
}

function drawView() {
  for (const button of document.querySelectorAll("#demand-view button")) {
    button.setAttribute("aria-pressed", button.value === view);
  }
  byId("density-key").hidden = view !== "living";
  byId("trip-key").hidden = view === "living";
  drawHours();
  if (view === "living") {
    drawing.showLiving();
    return;
  }

  const amounts = demand.zones.map((zone) => amountIn(zone[view]));
  const largest = largestCircle();
  drawing.showTrips(amounts, largest, drawing.COLORS[view], selected);
  const total = amounts.reduce((sum, amount) => sum + amount, 0);
  byId("trip-key").replaceChildren(
    `${roughly(total)} trips ${hour === null ? "in the whole day" : `between ${clock(hour)} and ${clock(hour + 1)}`}. `,
    `The largest circle possible is ${roughly(largest)} trips.`);
}

const amountIn = (hours) => (hour === null ? hours.reduce((sum, trips) => sum + trips, 0) : hours[hour]);

// One scale for every hour and both directions, so circles can be compared as the time changes.
function largestCircle() {
  const largest = (measure) => Math.max(1, ...demand.zones.flatMap((zone) => [measure(zone.setting_off), measure(zone.arriving)]));
  return largest((hours) => (hour === null ? amountIn(hours) : Math.max(...hours)));
}

const clock = (value) => `${String(value % 24).padStart(2, "0")}:00`;

// A bar for each hour. The bars are also the way to choose a time.
function drawHours() {
  const busiest = Math.max(...demand.trips_by_hour, 1);
  byId("hours").replaceChildren(...demand.trips_by_hour.map((trips, i) => {
    const button = smallButton("", () => chooseHour(i === hour ? null : i));
    button.title = `${clock(i)} to ${clock(i + 1)}: ${roughly(trips)} trips`;
    button.setAttribute("aria-label", button.title);
    button.setAttribute("aria-pressed", i === hour);
    const bar = document.createElement("i");
    bar.style.height = `${100 * trips / busiest}%`;
    button.append(bar);
    return button;
  }));
  byId("all-day").hidden = hour === null;
  byId("hours-title").textContent = hour === null ? "Trips through the day" : `${clock(hour)} to ${clock(hour + 1)}`;
}

byId("hours").addEventListener("keydown", (event) => {
  const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
  if (!step) return;
  event.preventDefault();
  chooseHour(((hour ?? (step > 0 ? -1 : 24)) + step + 24) % 24);
  byId("hours").children[hour].focus();
});

function drawDensityKey() {
  byId("density-key").replaceChildren("People in each hectare (100 m by 100 m)",
    ...drawing.DENSITY_STEPS.map(({ color, label }) => {
      const row = document.createElement("div");
      const swatch = document.createElement("span");
      swatch.className = "swatch";
      swatch.style.background = swatch.style.borderColor = color;
      row.append(swatch, label);
      return row;
    }));
}

// ---------------------------------------------------------------- coming and going

function buildSliders() {
  byId("flows").replaceChildren(...SLIDERS.map(({ id, label }) => {
    const row = document.createElement("fieldset");
    row.innerHTML = `
      <legend></legend>
      <div class="row">
        <input type="range" min="0" step="1" id="${id}-range">
        <input type="number" min="0" step="1" id="${id}-number"> <span>%</span>
      </div>
      <p class="hint" id="${id}-reason"></p>
      <label class="layer"><input type="checkbox" id="${id}-auto"> Estimate for me</label>`;
    row.querySelector("legend").textContent = label;
    const range = row.querySelector("[type=range]"), number = row.querySelector("[type=number]"), auto = row.querySelector("[type=checkbox]");
    range.setAttribute("aria-label", `${label}, percentage of residents`);
    number.setAttribute("aria-label", range.getAttribute("aria-label"));

    range.addEventListener("input", () => {
      number.value = range.value;
      auto.checked = false;
      byId(`${id}-reason`).textContent = `${roughly(range.value / 100 * demand.residents)} people.`;
    });
    range.addEventListener("change", sendSettings);
    number.addEventListener("change", () => {
      number.value = Math.min(Math.max(Number(number.value) || 0, 0), Number(number.max));
      range.value = number.value;
      auto.checked = false;
      sendSettings();
    });
    auto.addEventListener("change", sendSettings);
    return row;
  }));
}

function drawSliders() {
  for (const { id } of SLIDERS) {
    const { percent, people, automatic, reason, most_percent } = demand.coming_and_going[id];
    const range = byId(`${id}-range`), number = byId(`${id}-number`);
    range.max = number.max = most_percent;
    range.value = number.value = Math.round(percent);
    byId(`${id}-auto`).checked = automatic;
    byId(`${id}-reason`).textContent = `${roughly(people)} people. ${reason}`;
  }
}

function sendSettings() {
  const settings = Object.fromEntries(SLIDERS.map(({ id }) =>
    [id, byId(`${id}-auto`).checked ? null : Number(byId(`${id}-number`).value)]));
  run(async () => {
    await api.changePlaceSettings(locationId, settings);
    forget();
    await reload();             // which also draws the Settings page again
  });
}

// ---------------------------------------------------------------- one zone

drawing.onZoneClick((zone) => {
  selected = zone;
  if (view !== "living") drawView();
  showZone();
});

async function showZone() {
  byId("zone").hidden = selected === null;
  byId("zone-hint").hidden = selected !== null;
  if (selected === null) {
    drawing.clearConnections();
    return;
  }
  const zone = selected, wanted = demand;
  try {
    const details = await api.getZone(locationId, zone);
    if (zone !== selected || wanted !== demand) return;     // something else was clicked since
    drawZone(zone, details);
  } catch (error) {
    showStatus(error.message, "warning");
  }
}

function drawZone(number, details) {
  // When looking at arrivals, show who comes here. Otherwise, show where people go.
  const direction = view === "arriving" ? "coming" : "going";
  const { people, outside, by_purpose, zones } = details[direction];
  drawing.showConnections(number, zones);

  const facts = details.is_gateway ? ["A way in and out of the area"] : [
    [details.residents, "residents"], [details.jobs, "jobs"], [details.school_places, "school places"],
  ].filter(([amount]) => amount >= 1).map(([amount, label]) => `${roughly(amount)} ${label}`);
  byId("zone-name").textContent = details.name;
  byId("zone-facts").textContent = facts.join(", ");
  byId("zone-people").textContent = direction === "going"
    ? `${roughly(people)} outings start here each day. Click “Arriving” to see who comes here.`
    : `${roughly(people)} people come here each day.`;
  byId("zone-purposes").replaceChildren(...rows(by_purpose));
  byId("zone-connections-title").textContent = direction === "going" ? "Where they go most" : "Where they come from most";
  const inside = zones.filter(({ zone }) => !demand.zones[zone].is_gateway).slice(0, 5)
    .map(({ zone, people: count }) => ({ label: zone === number ? "Within this area" : demand.zones[zone].name, people: count }));
  if (outside >= 1) inside.unshift({ label: "Outside the circle", people: outside });
  byId("zone-connections").replaceChildren(...rows(inside));
}

byId("close-zone").addEventListener("click", () => {
  selected = null;
  drawView();
  showZone();
});

function drawTables() {
  byId("purposes").replaceChildren(...rows(demand.trips_by_purpose.map(({ label, trips }) => ({ label, people: trips }))));
  byId("groups").replaceChildren(...rows(demand.groups));
}

function rows(items) {
  return items.map(({ label, people }) => {
    const row = document.createElement("li");
    row.append(textSpan(label), textSpan(roughly(people)));
    return row;
  });
}

buildSliders();
drawDensityKey();
