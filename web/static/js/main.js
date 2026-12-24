// Connects the panel on the left to the map and the server.

import * as api from "./api.js";
import * as map from "./map.js";
import { ROAD_LAYERS, PLACE_LAYERS } from "./layers.js";

const START_RADIUS_M = 2000;
const byId = (id) => document.getElementById(id);
const inKm = (metres) => `${(metres / 1000).toFixed(1)} km`;

let settings;
let openId = null;      // id of the location on the map
let newCentre = null;   // { lat, lon } while a new location is being chosen
let busy = false;       // true while waiting for OpenStreetMap

// ---------------------------------------------------------------- saved locations

async function showSavedList() {
  const saved = await api.getSavedLocations();
  byId("saved-list").replaceChildren(...saved.map((location) => {
    const button = choiceButton(location.name, inKm(location.radius_m), () => openLocation(location.id));
    button.firstChild.setAttribute("aria-current", location.id === openId);
    return button;
  }));
  return saved;
}

async function openLocation(id) {
  showStatus("Opening the location…");
  try {
    const location = await api.getLocation(id);
    openId = id;
    const counts = map.showLocation(location);
    byId("sign-name").textContent = location.name;
    byId("sign-detail").textContent =
      `${inKm(location.radius_m)} radius, ${location.places.length.toLocaleString()} places`;
    showLayerList(counts);
    await showSavedList();
    showStatus("");
  } catch (error) {
    showStatus(error.message, "warning");
  }
}

function showLayerList(counts) {
  byId("layers").hidden = false;
  byId("layer-list").replaceChildren(...[...ROAD_LAYERS, ...PLACE_LAYERS]
    .filter(({ id }) => counts[id] > 0)
    .map(({ id, label, color, width }) => {
      const row = document.createElement("label");
      row.className = "layer";
      const checkbox = Object.assign(document.createElement("input"), { type: "checkbox", checked: map.isLayerVisible(id) });
      checkbox.addEventListener("change", () => map.setLayerVisible(id, checkbox.checked));
      const swatch = document.createElement("span");
      swatch.className = width ? "swatch road" : "swatch";
      swatch.style.background = color;
      row.append(checkbox, swatch, textSpan(label), textSpan(counts[id].toLocaleString()));
      return row;
    }));
}

// ---------------------------------------------------------------- choosing a new location

byId("search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  waitFor("Searching…", async () => {
    const matches = await api.searchPlaces(byId("search-text").value);
    byId("search-results").replaceChildren(...matches.map((match) =>
      choiceButton(match.full_name, "", () => chooseCentre(match, match.name))));
    return matches.length ? "" : "Nothing found. Check the spelling, or add the country.";
  });
});

map.onMapClick((point) => { if (!busy) chooseCentre(point); });

function chooseCentre({ lat, lon }, name) {
  newCentre = { lat, lon };
  if (name) byId("new-name").value = name;
  byId("search-results").replaceChildren();
  byId("pick-hint").textContent = "Click the map to move the circle.";
  byId("new-location").hidden = false;
  showStatus("");
  showRadius();
  // Only move the map after a search. After a click, the person is already there.
  map.showNewCircle(newCircle(), { zoomTo: Boolean(name) });
}

function newCircle() {
  return { ...newCentre, radius_m: Number(byId("radius").value) };
}

function showRadius() {
  const radius_m = Number(byId("radius").value);
  byId("radius-text").textContent = inKm(radius_m);
  byId("radius-warning").hidden = radius_m < settings.large_radius_m;
  byId("radius-warning").textContent = "Large area. It may be slow to download and use, so check the size first.";
}

byId("radius").addEventListener("input", () => {
  showRadius();
  showStatus("");       // an earlier size check no longer applies
  map.showNewCircle(newCircle());
});

// "change" fires once the slider is let go, so the map doesn't jump about mid-drag.
byId("radius").addEventListener("change", () => map.showNewCircle(newCircle(), { zoomTo: true }));

byId("check-size").addEventListener("click", () => {
  waitFor("Counting roads and buildings…", async () => {
    const size = await api.checkSize(newCircle());
    const message = `${size.roads.toLocaleString()} roads and ${size.places.toLocaleString()} places. ${size.advice}`;
    return { message, style: size.level === "fine" ? "" : "warning" };
  });
});

byId("new-location").addEventListener("submit", (event) => {
  event.preventDefault();
  waitFor("Downloading. A town takes seconds; a city can take a few minutes.", async () => {
    const { id } = await api.downloadLocation(newCircle(), byId("new-name").value);
    stopChoosing();
    await openLocation(id);
  });
});

byId("cancel").addEventListener("click", stopChoosing);

function stopChoosing() {
  newCentre = null;
  map.clearNewCircle();
  byId("new-location").reset();
  byId("radius").value = START_RADIUS_M;
  byId("new-location").hidden = true;
  byId("pick-hint").textContent = "Search for a place, or click anywhere on the map.";
  showStatus("");
}

// ---------------------------------------------------------------- helpers

// Run a slow task with the buttons switched off. The task can return a
// message to finish with, or { message, style }.
async function waitFor(message, task) {
  setBusy(true);
  showStatus(message);
  try {
    const result = await task();
    if (result !== undefined) showStatus(result.message ?? result, result.style);
  } catch (error) {
    showStatus(error.message, "warning");
  } finally {
    setBusy(false);
  }
}

function setBusy(value) {
  busy = value;
  document.querySelectorAll(".panel button, #new-location input").forEach((control) => { control.disabled = value; });
}

function showStatus(message, style = "") {
  byId("status").textContent = message;
  byId("status").className = style;
  byId("status").hidden = !message;
}

function choiceButton(text, detail, action) {
  const item = document.createElement("li");
  const button = document.createElement("button");
  button.type = "button";
  button.append(text, textSpan(detail));
  button.addEventListener("click", action);
  item.append(button);
  return item;
}

function textSpan(text) {
  const span = document.createElement("span");
  span.textContent = text;    // textContent, not innerHTML, so names can't run as code
  return span;
}

// ---------------------------------------------------------------- start

async function start() {
  settings = await api.getSettings();
  byId("radius").min = settings.min_radius_m;
  byId("radius").max = settings.max_radius_m;
  byId("radius").value = START_RADIUS_M;
  const saved = await showSavedList();
  if (saved.length) await openLocation(saved[0].id);
}

start().catch((error) => showStatus(error.message, "warning"));
