// The Map drawer: switching kinds of building and other details on and off.

import { CATEGORIES, OVERLAYS } from "./layers.js";
import * as map from "./map.js";
import { byId, textSpan } from "./ui.js";

// `counts` says how many there are of each thing in the open location.
export function listLayers(counts) {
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
