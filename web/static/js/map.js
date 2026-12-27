// Everything that is drawn on the map.
//
// Normally the map shows only the open location, drawn entirely from our own data. It has
// three views: the places themselves, the demand for travel (see demand-map.js), and the
// public transport network (see network-map.js). While an area is being chosen, it shows
// a world map to choose from.
//
// MapLibre works with "sources" (the data) and "layers" (how to draw it). Layers are
// drawn in the order they are added, so later ones appear on top.

import * as maplibre from "../vendor/maplibre-gl.mjs";
import { CATEGORIES, OVERLAYS } from "./layers.js";
import { addIcons } from "./icons.js";
import * as geojson from "./geojson.js";

const WORLD_MAP_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const CREDIT = '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
const PAPER = "#f7f7f4";        // ground inside the circle
const OUTSIDE = "#dfe5e6";      // everything beyond it
const INK = "#1b2a33";
const WATER = "#9fcbe4";
const ROUND = { "line-cap": "round", "line-join": "round" };
const FONT = ["Overpass"];
const EMPTY = { type: "FeatureCollection", features: [] };

const map = new maplibre.Map({
  container: "map",
  style: { version: 8, sources: {}, layers: [{ id: "outside", type: "background", paint: { "background-color": OUTSIDE } }] },
  center: [0, 30], zoom: 1, maxZoom: 19, renderWorldCopies: false,
  dragRotate: false, touchPitch: false,
  attributionControl: { compact: false, customAttribution: CREDIT },
});
map.touchZoomRotate.disableRotation();
map.keyboard.disableRotation();
map.addControl(new maplibre.NavigationControl({ showCompass: false }));
map.addControl(new maplibre.ScaleControl(), "bottom-left");

// Ids from layers.js that are switched off.
const hidden = new Set(OVERLAYS.filter((overlay) => overlay.startsHidden).map((overlay) => overlay.id));
let openLocation = null;
let choosing = false;
let view = null;            // "places", "demand" or "network"

// Sources that belong to one view, and are hidden in the others.
const ONLY_IN = {
  demand: ["density", "trips", "connections", "gateways"],
  network: ["tracks", "track-points", "obstacles", "routes", "route-legs", "detours", "real-stops", "network-stops", "dragging", "events", "walking", "road-loads", "stop-loads"],
};
// Layers that would get in the way of a view.
const HIDDEN_IN = {
  places: [],
  demand: ["grounds", "neighbourhoods", "neighbourhood-edges", "homes", "buildings", "building-edges",
    "one-way", "minor-street-names", "dots", "other-names", "bus-stops", "landmarks-2"],
  network: ["dots", "other-names", "bus-stops"],
};
// Routes need to stand out, so buildings and neighbourhoods are drawn faintly behind them.
const FADED_BEHIND_ROUTES = ["buildings", "homes", "neighbourhoods"];

const ROUTE_LINES = ["routes", "route-edges", "route-arrows"];
let routeLinesHidden = false;

const usualOpacity = {};

export { map as maplibreMap };

// Resolves once the map and its lettering are ready to draw on.
export const ready = Promise.all([
  new Promise((resolve) => map.once("load", resolve)),
  document.fonts.load("600 16px Overpass"),
]).then(addLayers);

// ---------------------------------------------------------------- how things look

// The map shows more as you zoom in:
//   from far away    districts, water, railways, main roads and the best-known landmarks
//   closer           each building, coloured by its purpose, and more landmarks
//   closest          every named place, bus stops and side street names
const BUILDINGS_FROM = 12.5;
const MORE_LANDMARKS_FROM = 14;
const EVERYTHING_FROM = 16.3;

// Smoothly change a value between zoom levels: byZoom(12, 1, 18, 8) is 1 at zoom 12, 8 at 18.
const byZoom = (...stops) => ["interpolate", ["exponential", 1.5], ["zoom"], ...stops];
const byCategory = (value) => ["match", ["get", "category"],
  ...CATEGORIES.flatMap((category) => [category.id, category[value]]), "#999999"];
const is = (property, value) => ["==", ["get", property], value];

async function addLayers() {
  const icons = { train: { symbol: "transport", color: INK, square: true }, tram: { symbol: "transport", color: INK, square: true }, bus: { symbol: "bus", color: INK, square: true } };
  for (const { id, edge } of CATEGORIES) {
    if (id !== "unknown" && id !== "home") icons[id] = { symbol: id, color: edge };
  }
  await addIcons(map, icons);

  for (const id of ["areas", "lines", "roads", "neighbourhoods", "homes", "shapes", "names", "stops", "beyond", "edge", "new-area"]) {
    map.addSource(id, { type: "geojson", data: EMPTY });
  }
  const add = (id, type, source, options) => map.addLayer({ id, type, source, ...options });

  // ---- ground
  add("paper", "fill", "edge", { paint: { "fill-color": PAPER } });
  add("districts", "fill", "areas", {
    filter: ["in", ["get", "kind"], ["literal", ["homes-area", "shops-area", "offices-area", "industry-area"]]],
    paint: {
      "fill-color": ["match", ["get", "kind"], "homes-area", "#f1e9dc", "shops-area", "#fbe9cb", "offices-area", "#e6eaf4", "#ebe7ef"],
      "fill-opacity": byZoom(12, 1, 16, 0.6),
    },
  });
  add("grounds", "fill", "shapes", { paint: {
    "fill-color": ["case", ["get", "park"], "#cfe3c0", byCategory("color")],
    "fill-opacity": ["case", ["get", "park"], 1, 0.22],
  } });
  add("green", "fill", "areas", { filter: is("kind", "green"), paint: { "fill-color": "#cfe3c0" } });
  add("water", "fill", "areas", { filter: is("kind", "water"), paint: { "fill-color": WATER } });
  add("river", "line", "lines", { filter: is("kind", "river"), layout: ROUND, paint: { "line-color": WATER, "line-width": byZoom(11, 3, 14, 5, 17, 9) } });

  // ---- neighbourhoods, which give way to their separate homes as you zoom in
  const homes = CATEGORIES.find((category) => category.id === "home");
  add("neighbourhoods", "fill", "neighbourhoods", { paint: {
    "fill-color": homes.color, "fill-opacity": byZoom(14, 1, 16, 0.35),
  } });
  add("neighbourhood-edges", "line", "neighbourhoods", { minzoom: 13, paint: { "line-color": homes.edge, "line-width": 0.8 } });
  add("homes", "fill", "homes", { minzoom: 15, paint: { "fill-color": homes.color, "fill-outline-color": homes.edge, "fill-opacity": byZoom(15, 0, 15.6, 1) } });

  // ---- roads, each drawn as a dark line with a slightly thinner light one on top
  const isMain = ["get", "main"];
  const road = (color, ...widths) => ({ layout: ROUND, paint: { "line-color": color, "line-width": byZoom(...widths) } });
  add("walkway", "line", "lines", { filter: is("kind", "walkway"), ...road("#e3e0da", 13, 0.6, 18, 12) });
  add("minor-edge", "line", "roads", { filter: ["!", isMain], minzoom: 13, ...road("#c3c9cc", 13, 1.2, 15, 4, 18, 17) });
  add("minor", "line", "roads", { filter: ["!", isMain], ...road("#ffffff", 11, 0.5, 13, 0.8, 15, 2.6, 18, 14.5) });
  add("main-edge", "line", "roads", { filter: isMain, ...road("#8d989e", 11, 2.6, 14, 6, 18, 26) });
  add("main", "line", "roads", { filter: isMain, ...road("#fff3c4", 11, 1.4, 14, 4, 18, 23) });

  // ---- buildings
  add("buildings", "fill", "shapes", { minzoom: BUILDINGS_FROM, paint: {
    "fill-color": byCategory("color"), "fill-opacity": byZoom(BUILDINGS_FROM, 0.5, 14, 1),
  } });
  add("building-edges", "line", "shapes", { minzoom: 14, paint: {
    "line-color": byCategory("edge"), "line-width": byZoom(14, 0.3, 16, 1, 18, 1.6),
  } });

  // ---- the same buildings with height, for 3D
  const tall = (color) => ({ paint: { "fill-extrusion-color": color, "fill-extrusion-height": ["get", "height"], "fill-extrusion-opacity": 0.92 } });
  add("homes-3d", "fill-extrusion", "homes", { minzoom: 14.5, ...tall(homes.color) });
  add("buildings-3d", "fill-extrusion", "shapes", { minzoom: 13.5, ...tall(byCategory("color")) });

  // ---- railways: a dark line with white dashes on top
  add("tramway", "line", "lines", { filter: is("kind", "tramway"), minzoom: 13, paint: { "line-color": "#8a949a", "line-width": byZoom(13, 0.6, 17, 1.6) } });
  add("railway", "line", "lines", { filter: is("kind", "railway"), paint: { "line-color": INK, "line-width": byZoom(11, 1.4, 15, 2.6, 18, 5) } });
  add("railway-dashes", "line", "lines", { filter: is("kind", "railway"), minzoom: 13, paint: { "line-color": "white", "line-width": byZoom(13, 0.6, 15, 1.3, 18, 3), "line-dasharray": [5, 5] } });

  add("one-way", "symbol", "roads", { filter: ["get", "one_way"], minzoom: 13.5,
    layout: { "symbol-placement": "line", "symbol-spacing": byZoom(14, 45, 18, 110), "text-field": "›", "text-font": FONT, "text-size": byZoom(14, 18, 18, 34), "text-keep-upright": false, "text-allow-overlap": true, "text-ignore-placement": true, "text-offset": [0, -0.05] },
    paint: { "text-color": "#a3195b", "text-halo-color": "white", "text-halo-width": 1.5 } });

  // ---- a sheet that hides anything sticking out of the circle, such as half a lake
  add("beyond", "fill", "beyond", { paint: { "fill-color": OUTSIDE } });
  add("edge", "line", "edge", { paint: { "line-color": "#00573f", "line-width": 3 } });

  // ---- words. When there isn't room for everything, layers added later win.
  const halo = { "text-halo-color": "white", "text-halo-width": 1.8 };
  const streetNames = { "symbol-placement": "line", "symbol-spacing": 400, "text-field": ["get", "name"], "text-font": FONT, "text-size": byZoom(14, 12, 18, 16) };
  add("minor-street-names", "symbol", "roads", { filter: ["!", isMain], minzoom: 16, layout: streetNames, paint: { "text-color": "#5c676d", ...halo } });
  add("main-street-names", "symbol", "roads", { filter: isMain, minzoom: 14, layout: streetNames, paint: { "text-color": "#3d474d", ...halo } });

  const label = (icon, options) => ({
    layout: {
      "icon-image": icon, "text-field": ["get", "name"], "text-font": FONT, "text-size": 14, "text-max-width": 9,
      "text-variable-anchor": ["top", "bottom", "left", "right"], "text-radial-offset": 1, "text-justify": "auto",
      "text-optional": true, ...options,
    },
    paint: { "text-color": INK, ...halo },
  });
  const namesByImportance = { "symbol-sort-key": ["-", 0, ["get", "importance"]] };
  add("dots", "circle", "names", { minzoom: EVERYTHING_FROM, paint: { "circle-color": byCategory("edge"), "circle-radius": 4.5, "circle-stroke-color": "white", "circle-stroke-width": 1.5 } });
  add("other-names", "symbol", "names", { minzoom: EVERYTHING_FROM, layout: {
    "text-field": ["get", "name"], "text-font": FONT, "text-size": 13, "text-max-width": 9,
    "text-variable-anchor": ["top", "bottom", "left", "right"], "text-radial-offset": 0.7, "text-justify": "auto", ...namesByImportance,
  }, paint: { "text-color": INK, ...halo } });
  add("bus-stops", "symbol", "stops", { filter: is("kind", "bus"), minzoom: 15, layout: { "icon-image": "bus", "icon-size": byZoom(15, 0.5, 18, 0.9), "icon-allow-overlap": true } });
  add("landmarks-2", "symbol", "names", { minzoom: MORE_LANDMARKS_FROM, ...label(["get", "category"], { "icon-size": 0.8, ...namesByImportance }) });
  add("landmarks-1", "symbol", "names", { ...label(["get", "category"], { "icon-size": 0.95, "text-size": 15, ...namesByImportance }) });
  add("stations", "symbol", "stops", { filter: ["any", is("kind", "train"), ["all", is("kind", "tram"), [">=", ["zoom"], 14]]], ...label(["get", "kind"], { "icon-size": ["match", ["get", "kind"], "train", 1.05, 0.7], "text-size": 15 }) });

  add("new-area-fill", "fill", "new-area", { paint: { "fill-color": "#00573f", "fill-opacity": 0.1 } });
  add("new-area-line", "line", "new-area", { paint: { "line-color": INK, "line-width": 3, "line-dasharray": [2, 2] } });
}

// ---------------------------------------------------------------- the open location

// Draw a location and return how many there are of each thing that has a count.
export function showLocation(location) {
  openLocation = location;
  const data = {
    areas: geojson.areaFeatures(location),
    lines: geojson.lineFeatures(location),
    roads: geojson.roadFeatures(location),
    neighbourhoods: geojson.neighbourhoodFeatures(location),
    homes: geojson.homeFeatures(location),
    shapes: geojson.shapeFeatures(location),
    names: geojson.nameFeatures(location),
    stops: geojson.stopFeatures(location),
    beyond: geojson.outsideFeature(location),
    edge: geojson.circleFeature(location),
  };
  for (const [id, features] of Object.entries(data)) map.getSource(id).setData(features);
  stopChoosing();

  const counts = { stops: location.stops.length, "one-way": location.roads.filter((road) => road.one_way).length };
  counts.home = location.neighbourhoods.length;
  for (const place of location.places) counts[place.category] = (counts[place.category] ?? 0) + 1;
  return counts;
}

// Forget the open location, for when it has been deleted.
export function closeLocation() {
  openLocation = null;
}

export const isLayerVisible = (id) => !hidden.has(id);

export function setLayerVisible(id, visible) {
  if (visible) hidden.delete(id);
  else hidden.add(id);
  applyVisibility();
}

export function setView(name) {
  if (name === view) return;
  view = name;
  map.getCanvas().style.cursor = "";
  for (const id of FADED_BEHIND_ROUTES) {
    usualOpacity[id] ??= map.getPaintProperty(id, "fill-opacity");
    map.setPaintProperty(id, "fill-opacity", name === "network" ? 0.35 : usualOpacity[id]);
  }
  applyVisibility();
}

// Hide the routes' own lines while something else is drawn in their place.
export function hideRouteLines(hide) {
  if (hide === routeLinesHidden) return;
  routeLinesHidden = hide;
  applyVisibility();
}

const BUILDINGS = ["buildings", "building-edges", "homes", "grounds", "homes-3d", "buildings-3d"];
const NAMES = ["minor-street-names", "main-street-names", "landmarks-1", "landmarks-2", "other-names", "dots"];
const FLAT = ["homes", "buildings", "building-edges"], TALL = ["homes-3d", "buildings-3d"];
let detail = { buildings: true, names: true };
let isTilted = false;

// Let the map be tilted and turned, and give the buildings height.
export function setTilted(tilted) {
  isTilted = tilted;
  map.setMaxPitch(tilted ? 68 : 60);
  for (const handler of [map.dragRotate, map.touchPitch]) {
    if (tilted) handler.enable();
    else handler.disable();
  }
  for (const part of [map.touchZoomRotate, map.keyboard]) {
    if (tilted) part.enableRotation();
    else part.disableRotation();
  }
  applyVisibility();
}

// Draw less, for slower computers. This only affects the view with the routes.
export function setDetail({ buildings, names, pixelRatio }) {
  detail = { buildings, names };
  if (map.getPixelRatio() !== pixelRatio) map.setPixelRatio(pixelRatio);
  applyVisibility();
}

function applyVisibility() {
  // While choosing, only the world map and the new circle are shown.
  const switchedOff = new Set([...CATEGORIES, ...OVERLAYS]
    .filter(({ id }) => hidden.has(id)).flatMap(({ layers }) => layers ?? []));
  for (const { id, source } of map.getStyle().layers) {
    if (!source) continue;
    const forChoosing = source === "world" || source === "new-area";
    const belongsElsewhere = Object.entries(ONLY_IN).some(([name, sources]) => name !== view && sources.includes(source));
    const inThisView = !belongsElsewhere && !HIDDEN_IN[view ?? "places"].includes(id);
    const visible = forChoosing === choosing && (choosing || inThisView) && !switchedOff.has(id)
      && (isTilted && view !== "demand" ? !FLAT.includes(id) : !TALL.includes(id))
      && !(routeLinesHidden && ROUTE_LINES.includes(id))
      && !(view === "network" && ((!detail.buildings && BUILDINGS.includes(id)) || (!detail.names && NAMES.includes(id))));
    map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");
  }

  const shown = ["!", ["in", ["get", "category"], ["literal", [...hidden]]]];
  map.setFilter("grounds", ["all", shown, ["get", "grounds"]]);
  map.setFilter("buildings-3d", ["all", shown, ["!", ["get", "grounds"]]]);
  map.setFilter("buildings", ["all", shown, ["!", ["get", "grounds"]]]);
  map.setFilter("building-edges", ["all", shown, ["!", ["get", "grounds"]]]);
  map.setFilter("landmarks-1", ["all", shown, is("landmark", 1)]);
  map.setFilter("landmarks-2", ["all", shown, is("landmark", 2)]);
  map.setFilter("dots", ["all", shown, is("landmark", 3)]);
  map.setFilter("other-names", ["all", shown, is("landmark", 3)]);
}

// ---------------------------------------------------------------- choosing a new area

// Show the world map. It is only loaded in this mode, so it costs nothing otherwise.
export function startChoosing() {
  if (choosing) return;
  choosing = true;
  map.setMaxBounds(null);
  map.setMinZoom(1);
  map.addSource("world", { type: "raster", tiles: [WORLD_MAP_URL], tileSize: 256, maxzoom: 19 });
  map.addLayer({ id: "world", type: "raster", source: "world", paint: { "raster-saturation": -0.7 } }, "new-area-fill");
  map.getCanvas().style.cursor = "crosshair";
  applyVisibility();
}

// Go back to the open location, and keep the map from wandering away from it.
export function stopChoosing() {
  choosing = false;
  if (map.getSource("world")) {
    map.removeLayer("world");
    map.removeSource("world");
  }
  map.getSource("new-area").setData(EMPTY);
  map.getCanvas().style.cursor = "";
  applyVisibility();
  if (!openLocation) return;

  map.setMaxBounds(null);
  map.setMinZoom(0);
  map.fitBounds(geojson.circleBounds(openLocation), { padding: roomForBars(), animate: false });
  map.setMinZoom(map.getZoom() - 0.5);
  map.setMaxBounds(geojson.circleBounds(openLocation, 4));
}

// Leave space around the circle for the sign at the top and the bar at the bottom.
function roomForBars() {
  const { clientHeight } = map.getContainer();
  return clientHeight < 500 ? 20 : { top: 78, bottom: 88, left: 30, right: 30 };
}

export function onDemandClick(action) {
  map.on("click", ({ point }) => {
    if (view === "demand" && !choosing) action(point);
  });
}

export function onNetworkEvent(name, action) {
  map.on(name, (event) => {
    if (view === "network" && !choosing) action(event);
  });
}

export function onChooseClick(action) {
  map.on("click", ({ lngLat }) => {
    if (!choosing) return;
    const { lat, lng } = lngLat.wrap();   // keeps longitude between -180 and 180
    action({ lat, lon: lng });
  });
}

export function showNewArea(circle, { zoomTo = false } = {}) {
  map.getSource("new-area").setData(geojson.circleFeature(circle));
  if (zoomTo) map.fitBounds(geojson.circleBounds(circle), { padding: 40, duration: 600 });
}
