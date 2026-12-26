// Draws the travel demand: where people live, and circles for the trips they make.

import { maplibreMap as map, onDemandClick } from "./map.js";

export const COLORS = { setting_off: "#c2571a", arriving: "#1f6fb5" };

// People living in each hectare (100 m by 100 m), and the colour from that number up.
export const DENSITY_STEPS = [
  { from: 0, color: "#eddbe8", label: "Under 20" },
  { from: 20, color: "#d6abcb", label: "20 to 40" },
  { from: 40, color: "#b97aaa", label: "40 to 60" },
  { from: 60, color: "#934a85", label: "60 to 90" },
  { from: 90, color: "#61215a", label: "Over 90" },
];

const EMPTY = { type: "FeatureCollection", features: [] };
const collection = (features) => ({ type: "FeatureCollection", features });
const feature = (type, coordinates, properties) => ({ type: "Feature", properties, geometry: { type, coordinates } });

let zones = [];

export function addDemandLayers() {
  for (const id of ["density", "trips", "connections", "gateways"]) map.addSource(id, { type: "geojson", data: EMPTY });

  const [first, ...rest] = DENSITY_STEPS;
  map.addLayer({ id: "density", type: "fill", source: "density", paint: {
    "fill-color": ["step", ["get", "density"], first.color, ...rest.flatMap(({ from, color }) => [from, color])],
    "fill-outline-color": "white",
  } }, "walkway");        // below the roads

  map.addLayer({ id: "connections", type: "line", source: "connections", layout: { "line-cap": "round" }, paint: {
    "line-color": "#1b2a33", "line-width": ["get", "width"], "line-opacity": 0.5,
  } }, "main-street-names");
  // "size" runs from 0 to 1. The circle's area, not its width, matches the number of trips.
  const radius = (pixels) => ["*", ["get", "size"], pixels];
  map.addLayer({ id: "trips", type: "circle", source: "trips", paint: {
    "circle-radius": ["interpolate", ["exponential", 1.5], ["zoom"], 11, radius(14), 14, radius(38), 17, radius(90)],
    "circle-color": ["get", "color"], "circle-opacity": 0.6,
    "circle-stroke-color": ["case", ["get", "selected"], "#1b2a33", "white"],
    "circle-stroke-width": ["case", ["get", "selected"], 3, 1.2],
  } }, "main-street-names");
  map.addLayer({ id: "gateways", type: "circle", source: "gateways", paint: {
    "circle-radius": 5, "circle-color": "white", "circle-stroke-color": "#00573f", "circle-stroke-width": 3,
  } }, "main-street-names");
  map.addLayer({ id: "gateway-names", type: "symbol", source: "gateways", layout: {
    "text-field": ["get", "name"], "text-font": ["Overpass"], "text-size": 13, "text-max-width": 9,
    "text-variable-anchor": ["top", "bottom", "left", "right"], "text-radial-offset": 0.8, "text-justify": "auto",
  }, paint: { "text-color": "#00573f", "text-halo-color": "white", "text-halo-width": 1.8 } });
}

// Load a location's demand. Nothing is shown until showLiving or showTrips is called.
export function setDemand(location, demand) {
  zones = demand.zones;
  map.getSource("density").setData(collection(location.neighbourhoods.flatMap((group, i) => {
    const { residents, zone } = demand.neighbourhoods[i];
    const hectares = group.shapes.reduce((total, shape) => total + areaOf(shape), 0) / 10_000;
    const density = hectares > 0 ? residents / hectares : 0;
    return group.shapes.map((shape) => feature("Polygon", [shape.map(([lat, lon]) => [lon, lat])], { density, zone }));
  })));
  map.getSource("gateways").setData(collection(zones.flatMap(({ name, lat, lon, is_gateway }, zone) =>
    (is_gateway ? [feature("Point", [lon, lat], { name, zone })] : []))));
  clearConnections();
}

export function showLiving() {
  map.setPaintProperty("density", "fill-opacity", 0.95);
  map.getSource("trips").setData(EMPTY);
}

// Draw a circle for each zone's trips. `amounts` has a number for each zone, and
// `largest` is the number that gets the biggest circle.
export function showTrips(amounts, largest, color, selected) {
  map.setPaintProperty("density", "fill-opacity", 0.35);
  map.getSource("trips").setData(collection(amounts.flatMap((amount, zone) => {
    if (amount < 1) return [];
    const { lat, lon } = zones[zone];
    return [feature("Point", [lon, lat], { zone, color, size: Math.sqrt(amount / largest), selected: zone === selected })];
  })));
}

// Draw lines from one zone to the zones it is most connected to.
export function showConnections(from, connections) {
  const most = Math.max(...connections.map(({ people }) => people), 1);
  const start = zones[from];
  map.getSource("connections").setData(collection(connections
    .filter(({ zone }) => zone !== from)
    .map(({ zone, people }) => feature("LineString", [[start.lon, start.lat], [zones[zone].lon, zones[zone].lat]],
      { width: 1 + 4 * people / most }))));
}

export function clearConnections() {
  map.getSource("connections").setData(EMPTY);
}

// Call action with the number of the zone that was clicked, or null for empty ground.
export function onZoneClick(action) {
  onDemandClick((point) => {
    const [hit] = map.queryRenderedFeatures(point, { layers: ["gateways", "trips", "density"] });
    action(hit ? hit.properties.zone : null);
  });
}

// Area of a shape in square metres, using the shoelace formula.
function areaOf(shape) {
  const metres = 111195, squeeze = Math.cos(shape[0][0] * Math.PI / 180);
  const flat = shape.map(([lat, lon]) => [(lon - shape[0][1]) * metres * squeeze, (lat - shape[0][0]) * metres]);
  const twice = flat.reduce((total, [x, y], i) => {
    const [nextX, nextY] = flat[(i + 1) % flat.length];
    return total + x * nextY - nextX * y;
  }, 0);
  return Math.abs(twice) / 2;
}
