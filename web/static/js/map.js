// Everything that is drawn on the map. Leaflet (the global L) does the panning,
// zooming and background; this file adds the location's roads and places.

import { ROAD_LAYERS, PLACE_LAYERS } from "./layers.js";

const BACKGROUND_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

const map = L.map("map", { preferCanvas: true }).setView([30, 0], 2);
L.tileLayer(BACKGROUND_URL, { maxZoom: 19, attribution: ATTRIBUTION }).addTo(map);
L.control.scale({ imperial: false }).addTo(map);
map.zoomControl.setPosition("topright");

let layers = {};            // layer id -> what Leaflet is drawing for it
let hiddenLayers = new Set();
let locationOutline = null; // edge of the open location
let newCircle = null;       // the area being chosen for a new location

// ---------------------------------------------------------------- open location

// Draw a location and return how many items are in each layer.
export function showLocation(location) {
  Object.values(layers).forEach((layer) => layer.remove());
  locationOutline?.remove();
  layers = {};
  const counts = {};

  locationOutline = L.circle([location.lat, location.lon], {
    radius: location.radius_m, color: "#00573f", weight: 2, fill: false, interactive: false,
  }).addTo(map);

  for (const { id, color, width, includes } of ROAD_LAYERS) {
    const roads = location.roads.filter(includes);
    counts[id] = roads.length;
    // One Leaflet object can hold many lines, which is far quicker than one each.
    layers[id] = L.polyline(roads.map((road) => road.points), { color, weight: width, interactive: false });
  }
  for (const { id, color, size } of PLACE_LAYERS) {
    const places = location.places.filter((place) => place.category === id);
    counts[id] = places.length;
    layers[id] = L.layerGroup(places.map((place) => L.circle([place.lat, place.lon], {
      radius: size, stroke: false, fillColor: color, fillOpacity: 0.85, interactive: false,
    })));
  }

  redraw();
  map.fitBounds(locationOutline.getBounds());
  return counts;
}

export function setLayerVisible(id, visible) {
  if (visible) hiddenLayers.delete(id);
  else hiddenLayers.add(id);
  redraw();
}

export const isLayerVisible = (id) => !hiddenLayers.has(id);

// Remove and re-add everything so the drawing order always matches layers.js.
function redraw() {
  for (const { id } of [...ROAD_LAYERS, ...PLACE_LAYERS]) {
    layers[id].remove();
    if (isLayerVisible(id)) layers[id].addTo(map);
  }
}

// ---------------------------------------------------------------- choosing a new area

export function onMapClick(action) {
  map.on("click", ({ latlng }) => {
    const { lat, lng } = latlng.wrap();   // keeps longitude between -180 and 180
    action({ lat, lon: lng });
  });
}

export function showNewCircle({ lat, lon, radius_m }, { zoomTo = false } = {}) {
  newCircle?.remove();
  newCircle = L.circle([lat, lon], {
    radius: radius_m, color: "#1b2a33", weight: 3, dashArray: "8 8", fillOpacity: 0.06, interactive: false,
  }).addTo(map);
  if (zoomTo) map.fitBounds(newCircle.getBounds());
}

export function clearNewCircle() {
  newCircle?.remove();
  newCircle = null;
}
