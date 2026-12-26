// Starts the page, and passes clicks on the map to whichever mode is in use.

import * as api from "./api.js";
import { addDemandLayers } from "./demand-map.js";
import * as editor from "./editor.js";
import { addLiveLayer, vehicleAt } from "./live-map.js";
import * as locations from "./locations.js";
import * as map from "./map.js";
import { addNetworkLayers, clearNetwork, drawNetwork, onNetworkPointer } from "./network-map.js";
import { onPlanChange, plan } from "./plan.js";
import "./plan-list.js";
import { addResultLayers } from "./results-map.js";
import { isEditing, onScreenChange } from "./screen.js";
import { setAdjustable } from "./settings.js";
import { byId, showStatus } from "./ui.js";
import { apply as applyVisuals } from "./visuals.js";
import * as watch from "./watch.js";

// ---------------------------------------------------------------- the network on the map

function drawMap() {
  if (!plan.answer) clearNetwork();
  else if (isEditing()) drawNetwork(plan.answer, { editing: editor.editedRoute(), stop: editor.chosenStop() });
  else drawNetwork(plan.answer, { highlighted: watch.chosen("route"), stop: watch.chosen("stop") });
}

onPlanChange(() => {
  if (plan.answer) byId("sign-detail").textContent = plan.answer.network.name;
  drawMap();
});
onScreenChange((now, before) => { if (now.mode !== before.mode) drawMap(); });
editor.onSelect(drawMap);
watch.onSelect(drawMap);
watch.onEditRoute(editor.edit);

onNetworkPointer({
  canDrag: isEditing,       // in Watch mode, nothing can be moved
  isVehicle: (pixel) => vehicleAt(pixel) !== null,
  click(what, point, pixel) {
    if (!plan.answer) return;
    if (isEditing()) editor.click(what, point);
    else watch.click(what, vehicleAt(pixel));
  },
  drop(what, point) {
    if (plan.answer) editor.drop(what, point);
  },
});

// ---------------------------------------------------------------- start

async function start() {
  await map.ready;
  addDemandLayers();
  addNetworkLayers();
  addResultLayers();
  addLiveLayer();
  applyVisuals();
  const fromServer = await api.getSettings();
  // After an update, an old copy of the server can still be running in another terminal.
  // It would send this new page data in the old form, so stop and explain instead.
  if (fromServer.version !== api.VERSION) {
    throw new Error("An older copy of the app is still running. Press Ctrl+C in every terminal, run python run.py again, then reload this page.");
  }
  setAdjustable(fromServer.adjustable);
  await locations.start(fromServer);
}

start().catch((error) => showStatus(error.message, "warning"));
