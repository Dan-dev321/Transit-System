// What is on the screen: which mode, which drawer, and which view of the map.
//
// Everything about the layout is in `state`. Other files call update() to change it, and
// the page is then redrawn to match, so the parts can't disagree with each other.

import * as map from "./map.js";
import { byId, showStatus } from "./ui.js";

const RIGHT_DRAWERS = ["buildings", "people", "results", "settings"];
// The map shows the network, unless one of these drawers is open.
const VIEW_FOR = { buildings: "places", people: "demand" };

const state = {
  mode: "watch",            // or "edit" or "events"
  drawer: null,             // "locations", one of RIGHT_DRAWERS, or null
  hasLocation: false,
  isOutdated: false,        // the open location was saved by an older version
  choosing: false,          // picking a new area on the world map
};
const listeners = [];

export const isEditing = () => state.mode === "edit";
export const isPlanningEvents = () => state.mode === "events";
export const isOpen = (drawer) => state.drawer === drawer;
export const isNetworkShown = () => state.hasLocation && !state.isOutdated && !state.choosing && !(state.drawer in VIEW_FOR);

// Call action(state, before) whenever something about the screen changes.
export const onScreenChange = (action) => listeners.push(action);

export function update(changes) {
  const before = { ...state };
  Object.assign(state, changes);
  if (state.choosing) state.drawer = "locations";
  if (state.choosing || !state.hasLocation || state.isOutdated) state.mode = "watch";
  draw();
  for (const listener of listeners) listener(state, before);
}

function draw() {
  const { mode, drawer, hasLocation, isOutdated, choosing } = state;
  const ready = hasLocation && !isOutdated && !choosing;
  document.body.dataset.mode = mode;
  document.body.dataset.rightDrawer = RIGHT_DRAWERS.includes(drawer) || mode === "events";
  byId("modes").hidden = !ready;
  for (const id of ["clock", "corner", "map-tools"]) byId(id).hidden = !ready;
  byId("events").hidden = !ready || mode !== "events";
  byId("watch-bar").hidden = !ready || mode !== "watch";
  byId("edit-bar").hidden = !ready || mode !== "edit";
  byId("plans").hidden = !ready;
  byId("saved").hidden = choosing;
  byId("old-location").hidden = !hasLocation || !isOutdated || choosing;

  for (const id of ["locations", ...RIGHT_DRAWERS]) byId(id).hidden = drawer !== id;
  byId("sign").setAttribute("aria-expanded", drawer === "locations");
  for (const button of document.querySelectorAll("[data-drawer]")) {
    button.setAttribute("aria-pressed", button.dataset.drawer === drawer);
  }
  for (const button of document.querySelectorAll("#modes button")) {
    button.setAttribute("aria-pressed", button.value === mode);
  }
  map.setView(ready ? VIEW_FOR[drawer] ?? "network" : "places");
}

// Events fill the side of the screen, and the figures for editing are in the bar at the bottom,
// so the other drawers belong to Watch mode. Settings are useful while editing too.
function toggle(drawer) {
  const mode = ["locations", "settings"].includes(drawer) && !isPlanningEvents() ? state.mode : "watch";
  update({ mode, drawer: state.drawer === drawer ? null : drawer });
}

byId("sign").addEventListener("click", () => toggle("locations"));
for (const button of document.querySelectorAll("[data-drawer]")) {
  button.addEventListener("click", () => toggle(button.dataset.drawer));
}
for (const button of document.querySelectorAll("#modes button")) {
  button.addEventListener("click", () => {
    showStatus("");
    update({ mode: button.value, drawer: null });
  });
}
document.addEventListener("keydown", ({ key }) => {
  if (key === "Escape" && state.drawer && !state.choosing) update({ drawer: null });
});

// The bar can take two lines in a narrow window, so everything under it has to know its height.
new ResizeObserver(() => {
  document.body.style.setProperty("--bar", `${byId("bar").offsetHeight}px`);
}).observe(byId("bar"));
