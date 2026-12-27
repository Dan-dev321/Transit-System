// The 2D/3D button. In 3D the map tilts and turns, buildings have height, and buses close up
// are models.

import { maplibreMap as map, setTilted } from "./map.js";
import { showStatus } from "./ui.js";

const TILT = 55, CLOSE_ENOUGH = 15;
let on = false, hasExplained = false;
let buses = null;               // the module that draws the buses, once it has loaded

export const is3D = () => on;
export const buses3D = () => (on ? buses : null);

const button = Object.assign(document.createElement("button"), { type: "button", id: "view-3d", textContent: "3D" });
button.title = "Tilt the map";
button.setAttribute("aria-pressed", false);
button.addEventListener("click", () => set3D(!on));

// The map's own buttons sit together, so join them.
const holder = document.createElement("div");
holder.className = "maplibregl-ctrl maplibregl-ctrl-group";
holder.append(button);
map.addControl({ onAdd: () => holder, onRemove: () => holder.remove() });

export async function set3D(wanted) {
  if (wanted === on) return;
  on = wanted;
  button.setAttribute("aria-pressed", on);
  setTilted(on);
  // From far away there is little to see, so go closer.
  map.easeTo({ pitch: on ? TILT : 0, bearing: 0, duration: 900, ...(on && map.getZoom() < CLOSE_ENOUGH ? { zoom: CLOSE_ENOUGH } : {}) });
  if (!on) return;
  if (!hasExplained) showStatus("To turn the map, hold the right mouse button and drag. On a touch screen, twist with two fingers.");
  hasExplained = true;
  if (buses) return;
  try {
    const loaded = await import("./buses-3d.js");
    map.addLayer(loaded.layer, "network-stop-names");
    buses = loaded;
  } catch (error) {
    console.error(error);
    showStatus("This browser couldn't load the bus models, so buses stay as pictures.", "warning");
  }
}
