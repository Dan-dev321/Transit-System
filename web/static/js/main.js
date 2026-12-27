// Starts the page, and passes clicks on the map to whichever mode is in use.

import * as api from "./api.js";
import { addDemandLayers } from "./demand-map.js";
import * as editor from "./editor.js";
import * as events from "./events.js";
import { addEventLayers } from "./events-map.js";
import { addLiveLayer, vehicleAt } from "./live-map.js";
import { setUsualGarage } from "./garage.js";
import * as locations from "./locations.js";
import * as map from "./map.js";
import * as tracks from "./tracks.js";
import { addNetworkLayers, clearNetwork, drawNetwork, onNetworkPointer } from "./network-map.js";
import { onPlanChange, plan } from "./plan.js";
import "./plan-list.js";
import { addResultLayers } from "./results-map.js";
import { isEditing, isPlanningEvents, onScreenChange } from "./screen.js";
import { setAdjustable } from "./settings.js";
import { byId, showStatus } from "./ui.js";
import { set3D } from "./view-3d.js";
import { apply as applyVisuals } from "./visuals.js";
import * as watch from "./watch.js";

// ---------------------------------------------------------------- the network on the map

function drawMap() {
  if (!plan.answer) clearNetwork();
  else if (tracks.isLaying()) drawNetwork(plan.answer, { laying: tracks.chosen(), stop: tracks.chosen().station });
  else if (isEditing()) drawNetwork(plan.answer, { editing: editor.editedRoute(), stop: editor.chosenStop() });
  else drawNetwork(plan.answer, { highlighted: watch.chosen("route"), stop: watch.chosen("stop") });
}

onPlanChange(() => {
  byId("sign").title = plan.answer ? `${plan.answer.network.name}. Press to change it` : "";
  drawMap();
});
onScreenChange((now, before) => {
  if (now.mode !== before.mode) drawMap();
  if (now.choosing) set3D(false);           // the world map is flat
});
editor.onSelect(drawMap);
tracks.onChange(drawMap);
watch.onSelect(drawMap);
watch.onEditRoute(editor.edit);

onNetworkPointer({
  canDrag: isEditing,       // in Watch mode, nothing can be moved
  isVehicle: (pixel) => vehicleAt(pixel) !== null,
  click(what, point, pixel) {
    if (!plan.answer) return;
    if (tracks.isLaying()) tracks.click(what);
    else if (isEditing()) editor.click(what, point);
    else if (isPlanningEvents()) events.click(point);
    else watch.click(what, vehicleAt(pixel));
  },
  drop(what, point) {
    if (plan.answer) (tracks.isLaying() ? tracks : editor).drop(what, point);
  },
  isLaying: tracks.isLaying,
  doubleClick(point) {
    if (plan.answer) tracks.doubleClick(point);
  },
});

// ---------------------------------------------------------------- start

async function start() {
  await map.ready;
  addDemandLayers();
  addNetworkLayers();
  addResultLayers();
  addEventLayers();
  addLiveLayer();
  applyVisuals();
  const fromServer = await api.getSettings();
  // After an update, an old copy of the server can still be running in another terminal.
  // It would send this new page data in the old form, so stop and explain instead.
  if (fromServer.version !== api.VERSION) {
    throw new Error("An older copy of the app is still running. Press Ctrl+C in every terminal, run python run.py again, then reload this page.");
  }
  setAdjustable(fromServer.adjustable);
  setUsualGarage(fromServer.usual_garage);
  events.setExamples(fromServer.event_examples, fromServer.day_examples, fromServer.purposes);
  await locations.start(fromServer);
}

start().catch((error) => showStatus(error.message, "warning"));
