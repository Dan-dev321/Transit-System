// Connects the panel on the left to the map and the server.

import * as api from "./api.js";
import * as map from "./map.js";
import * as demand from "./demand.js";
import { addDemandLayers } from "./demand-map.js";
import * as network from "./network.js";
import { addNetworkLayers } from "./network-map.js";
import { addResultLayers } from "./results-map.js";
import * as results from "./results.js";
import { CATEGORIES, OVERLAYS } from "./layers.js";
import { byId, inKm, isBusy, showStatus, smallButton, textSpan, waitFor } from "./ui.js";

const START_RADIUS_M = 2000;
const DOWNLOADING = "Downloading. A town takes seconds; a city can take a few minutes.";

let settings;
let openId = null;      // id of the location on the map
let newCentre = null;   // { lat, lon } once the middle of a new area is chosen
let isOutdated = false; // true if the open location was saved by an older version
let view = "places";    // or "demand" or "network": which tab of the panel is open

// ---------------------------------------------------------------- saved locations

async function showSavedList() {
  const saved = await api.getSavedLocations();
  byId("saved-list").replaceChildren(...saved.map((location) => {
    const row = choiceButton(location.name, inKm(location.radius_m), () => openLocation(location.id));
    row.firstChild.setAttribute("aria-current", location.id === openId);
    const remove = smallButton("×", () => askToDelete(row, location));
    remove.className = "remove";
    remove.title = `Delete ${location.name}`;
    remove.setAttribute("aria-label", remove.title);
    row.append(remove);
    return row;
  }));
  return saved;
}

// Swap the row for a question, so that one stray click can't delete anything.
function askToDelete(row, location) {
  const question = document.createElement("li");
  question.className = "confirm";
  const keep = smallButton("Keep", () => {
    question.replaceWith(row);
    row.lastChild.focus();
  });
  question.append(textSpan(`Delete ${location.name}?`), smallButton("Delete", () => deleteLocation(location.id)), keep);
  row.replaceWith(question);
  keep.focus();
}

function deleteLocation(id) {
  waitFor("Deleting…", async () => {
    await api.deleteLocation(id);
    if (id === openId) await openAnother();
    else await showSavedList();
    return "";
  });
}

// The open location has gone, so show the first of the others, or the world map.
async function openAnother() {
  openId = null;
  isOutdated = false;
  map.closeLocation();
  const saved = await showSavedList();
  if (saved.length) {
    await openLocation(saved[0].id);
  } else {
    byId("sign-name").textContent = "Transit System";
    byId("sign-detail").textContent = "Choose a location to begin";
    showWorldMap();
  }
}

async function openLocation(id) {
  showStatus("Opening the location…");
  try {
    const location = await api.getLocation(id);
    openId = id;
    isOutdated = location.format !== settings.location_format;
    location.neighbourhoods ??= [];     // these are missing from older files
    location.stops ??= [];
    location.scenery ??= [];
    resetForm();
    const counts = map.showLocation(location);
    byId("sign-name").textContent = location.name;
    const homes = location.neighbourhoods.reduce((total, group) => total + group.homes, 0);
    byId("sign-detail").textContent =
      `${inKm(location.radius_m)} radius, ${homes.toLocaleString()} homes, ${location.places.length.toLocaleString()} other places`;
    showLayerList(counts);
    demand.setLocation(id, location);
    results.setLocation(id, location);
    network.setLocation(id);
    await showSavedList();
    await showView(isOutdated ? "places" : view);
    showStatus("");
  } catch (error) {
    showStatus(error.message, "warning");
  }
}

// Switch between the tabs. Each one is only loaded when it is asked for.
async function showView(name) {
  view = name;
  map.setView(name);
  for (const tab of document.querySelectorAll("#views button")) tab.setAttribute("aria-pressed", tab.value === name);
  showSections();
  if (name === "demand") await demand.show();
  if (name === "network") await network.show();
}

for (const tab of document.querySelectorAll("#views button")) {
  tab.addEventListener("click", () => showView(tab.value).catch((error) => showStatus(error.message, "warning")));
}

// Only show the parts of the panel that suit what is on the map.
function showSections({ choosing = false } = {}) {
  const hasLocation = Boolean(openId) && !choosing;
  byId("saved").hidden = choosing;
  byId("views").hidden = !hasLocation || isOutdated;
  byId("layers").hidden = !hasLocation || view !== "places";
  byId("demand").hidden = !hasLocation || view !== "demand";
  byId("network").hidden = !hasLocation || view !== "network";
  byId("old-location").hidden = !hasLocation || !isOutdated;
}

function showLayerList(counts) {
  byId("category-list").replaceChildren(...[...CATEGORIES].reverse()
    .filter(({ id }) => counts[id]).map((category) => layerSwitch(category, counts[category.id])));
  byId("overlay-list").replaceChildren(...OVERLAYS.map((overlay) => layerSwitch(overlay, counts[overlay.id])));
}

function layerSwitch({ id, label, color, edge }, count) {
  const row = document.createElement("label");
  row.className = "layer";
  const checkbox = Object.assign(document.createElement("input"), { type: "checkbox", checked: map.isLayerVisible(id) });
  checkbox.addEventListener("change", () => map.setLayerVisible(id, checkbox.checked));
  row.append(checkbox);
  if (color) {
    const swatch = document.createElement("span");
    swatch.className = "swatch";
    swatch.style.background = color;
    swatch.style.borderColor = edge;
    row.append(swatch);
  }
  row.append(textSpan(label), textSpan(count?.toLocaleString() ?? ""));
  return row;
}

for (const id of ["download-again", "update-location"]) {
  byId(id).addEventListener("click", () => {
    waitFor(DOWNLOADING, async () => {
      await api.downloadAgain(openId);
      await openLocation(openId);
    });
  });
}

// ---------------------------------------------------------------- choosing a new location

byId("pick-on-map").addEventListener("click", showWorldMap);
byId("stop-picking").addEventListener("click", stopChoosing);

function showWorldMap() {
  map.startChoosing();
  showSections({ choosing: true });
  byId("pick-start").hidden = true;
  byId("pick-hint").hidden = false;
  byId("stop-picking").hidden = !openId;
  showStatus("");
}

byId("search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  waitFor("Searching…", async () => {
    const matches = await api.searchPlaces(byId("search-text").value);
    byId("search-results").replaceChildren(...matches.map((match) =>
      choiceButton(match.full_name, "", () => chooseCentre(match, match.name))));
    return matches.length ? "" : "Nothing found. Check the spelling, or add the country.";
  });
});

map.onChooseClick((point) => { if (!isBusy()) chooseCentre(point); });

function chooseCentre({ lat, lon }, name) {
  showWorldMap();
  newCentre = { lat, lon };
  if (name) byId("new-name").value = name;
  byId("search-results").replaceChildren();
  byId("pick-hint").hidden = true;
  byId("new-location").hidden = false;
  showRadius();
  // Only move the map after a search. After a click, the person is already there.
  map.showNewArea(newCircle(), { zoomTo: Boolean(name) });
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
  map.showNewArea(newCircle());
});

// "change" fires once the slider is let go, so the map doesn't jump about mid-drag.
byId("radius").addEventListener("change", () => map.showNewArea(newCircle(), { zoomTo: true }));

byId("check-size").addEventListener("click", () => {
  waitFor("Counting roads and buildings…", async () => {
    const size = await api.checkSize(newCircle());
    const message = `${size.roads.toLocaleString()} roads and ${size.places.toLocaleString()} places. ${size.advice}`;
    return { message, style: size.level === "fine" ? "" : "warning" };
  });
});

byId("new-location").addEventListener("submit", (event) => {
  event.preventDefault();
  waitFor(DOWNLOADING, async () => {
    const { id } = await api.downloadLocation(newCircle(), byId("new-name").value);
    await openLocation(id);
  });
});

byId("cancel").addEventListener("click", stopChoosing);

function stopChoosing() {
  resetForm();
  map.stopChoosing();
  if (!openId) showWorldMap();      // there is no location to go back to
  showStatus("");
}

function resetForm() {
  newCentre = null;
  showSections();
  byId("new-location").reset();
  byId("radius").value = START_RADIUS_M;
  byId("new-location").hidden = true;
  byId("search-results").replaceChildren();
  byId("pick-start").hidden = false;
  byId("pick-hint").hidden = true;
}

// ---------------------------------------------------------------- helpers

function choiceButton(text, detail, action) {
  const item = document.createElement("li");
  const button = document.createElement("button");
  button.type = "button";
  button.append(text, textSpan(detail));
  button.addEventListener("click", action);
  item.append(button);
  return item;
}

// ---------------------------------------------------------------- start

async function start() {
  await map.ready;
  addDemandLayers();
  addNetworkLayers();
  addResultLayers();
  settings = await api.getSettings();
  checkVersion();
  byId("radius").min = settings.min_radius_m;
  byId("radius").max = settings.max_radius_m;
  byId("radius").value = START_RADIUS_M;
  const saved = await showSavedList();
  if (saved.length) await openLocation(saved[0].id);
  else showWorldMap();
}

// After an update, an old copy of the server can still be running in another terminal.
// It would send this new page data in the old form, so stop and explain instead.
function checkVersion() {
  if (settings.version !== api.VERSION) {
    throw new Error("An older copy of the app is still running. Press Ctrl+C in every terminal, run python run.py again, then reload this page.");
  }
}

start().catch((error) => showStatus(error.message, "warning"));
