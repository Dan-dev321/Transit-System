// The drawer under the green sign: opening, deleting and adding locations.

import * as api from "./api.js";
import { listLayers } from "./buildings.js";
import * as demand from "./demand.js";
import * as events from "./events.js";
import * as map from "./map.js";
import * as plan from "./plan.js";
import * as results from "./results.js";
import { update } from "./screen.js";
import * as settings from "./settings.js";
import { byId, inKm, isBusy, showStatus, smallButton, textSpan, waitFor } from "./ui.js";

const START_RADIUS_M = 2000;
const DOWNLOADING = "Downloading. A town takes seconds; a city can take a few minutes.";

let limits;             // the smallest and largest radius, and so on, from the server
let openId = null;      // id of the location on the map
let newCentre = null;   // { lat, lon } once the middle of a new area is chosen

// Open the first saved location, or the world map if there are none.
export async function start(fromServer) {
  limits = fromServer;
  byId("radius").min = limits.min_radius_m;
  byId("radius").max = limits.max_radius_m;
  byId("radius").value = START_RADIUS_M;
  const saved = await showSavedList();
  if (saved.length) await openLocation(saved[0].id);
  else showWorldMap();
}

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
  map.closeLocation();
  update({ hasLocation: false, isOutdated: false });
  plan.setLocation(null);
  events.setLocation(null);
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
    const isOutdated = location.format !== limits.location_format;
    location.neighbourhoods ??= [];     // these are missing from older files
    location.stops ??= [];
    location.scenery ??= [];
    resetForm();
    const counts = map.showLocation(location);
    byId("sign-name").textContent = location.name;
    byId("sign-detail").textContent = isOutdated ? "Needs downloading again" : `${inKm(location.radius_m)} radius`;
    byId("plans-for").textContent = location.name;
    listLayers(counts);
    demand.setLocation(id, location);
    results.setLocation(location);
    settings.setLocation(location.name);
    update({ hasLocation: true, isOutdated, choosing: false, mode: "watch", drawer: null });
    showStatus("");
    await showSavedList();
    events.listPlaces(location);
    events.setLocation(isOutdated ? null : id, location);
    await plan.setLocation(isOutdated ? null : id);
  } catch (error) {
    showStatus(error.message, "warning");
  }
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
  update({ choosing: true });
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
  byId("radius-warning").hidden = radius_m < limits.large_radius_m;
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
  update({ choosing: false, drawer: null });
  if (!openId) showWorldMap();      // there is no location to go back to
  showStatus("");
}

function resetForm() {
  newCentre = null;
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
