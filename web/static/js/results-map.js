// Draws how far people live from a stop, and how many travel along each road.

import { maplibreMap as map } from "./map.js";

const EMPTY = { type: "FeatureCollection", features: [] };
const collection = (features) => ({ type: "FeatureCollection", features });
const feature = (type, coordinates, properties) => ({ type: "Feature", properties, geometry: { type, coordinates } });
const flip = ([lat, lon]) => [lon, lat];
let onScreen = false;       // whether passengers are being shown instead of routes
const COLORS = { easy: "#2a8571", further: "#a5d3c5", too_far: "#ee9a5f" };

export function addResultLayers() {
  for (const id of ["walking", "road-loads", "stop-loads"]) map.addSource(id, { type: "geojson", data: EMPTY });
  map.addLayer({ id: "walking", type: "fill", source: "walking", paint: {
    "fill-color": ["get", "color"], "fill-opacity": 0.85, "fill-outline-color": "white",
  } }, "walkway");
  // Each direction is drawn on its own side of the road.
  const size = (at11, at14, at17) => ["interpolate", ["exponential", 1.5], ["zoom"],
    ...[[11, at11], [14, at14], [17, at17]].flatMap(([zoom, pixels]) => [zoom, ["+", 1, ["*", ["get", "size"], pixels]]])];
  const half = (at11, at14, at17) => ["interpolate", ["exponential", 1.5], ["zoom"],
    ...[[11, at11], [14, at14], [17, at17]].flatMap(([zoom, pixels]) => [zoom, ["-", ["/", ["+", 1, ["*", ["get", "size"], pixels]], -2], 0.5]])];
  map.addLayer({ id: "road-loads", type: "line", source: "road-loads", layout: { "line-join": "round" }, paint: {
    "line-color": "#33206b", "line-width": size(7, 18, 40), "line-offset": half(7, 18, 40), "line-opacity": 0.85,
  } }, "real-stops");
  map.addLayer({ id: "stop-loads", type: "circle", source: "stop-loads", paint: {
    "circle-color": "#ffcb1f", "circle-stroke-color": "#1b2a33", "circle-stroke-width": 1.5, "circle-opacity": 0.9,
    "circle-radius": ["interpolate", ["exponential", 1.5], ["zoom"], 11, ["*", 9, ["get", "size"]], 14, ["*", 22, ["get", "size"]], 17, ["*", 44, ["get", "size"]]],
  } }, "network-stops");
}

// The routes' own lines would hide the number of passengers, so they make way for it.
function showRouteLines(visible) {
  for (const id of ["routes", "route-edges", "route-arrows"]) {
    map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");
  }
}

export function clear() {
  if (map.getLayer("routes") && onScreen) showRouteLines(true);
  onScreen = false;
  for (const id of ["walking", "road-loads", "stop-loads"]) map.getSource(id)?.setData(EMPTY);
}

// Returns the colours and their meanings.
export function showWalking(location, { walk_from_homes, easy_walk_min, longest_walk_min }) {
  clear();
  const colorOf = (minutes) => (minutes === null || minutes > longest_walk_min ? COLORS.too_far
    : minutes > easy_walk_min ? COLORS.further : COLORS.easy);
  map.getSource("walking").setData(collection(location.neighbourhoods.flatMap(({ shapes }, i) =>
    shapes.map((shape) => feature("Polygon", [shape.map(flip)], { color: colorOf(walk_from_homes[i]) })))));
  return [
    { color: COLORS.easy, label: `Up to ${easy_walk_min} minutes` },
    { color: COLORS.further, label: `${easy_walk_min} to ${longest_walk_min} minutes` },
    { color: COLORS.too_far, label: `Over ${longest_walk_min} minutes, too far for most` },
  ];
}

// Returns the most people on any road in one direction.
export function showPassengers({ loads, stops, network }) {
  clear();
  showRouteLines(false);
  onScreen = true;
  const busiest = Math.max(0, ...loads.map(({ people }) => people));
  map.getSource("road-loads").setData(collection(loads.map(({ people, points }) =>
    feature("LineString", points.map(flip), { size: people / busiest }))));
  const most = Math.max(1, ...Object.values(stops));
  map.getSource("stop-loads").setData(collection(network.stops.filter(({ id }) => stops[id] >= 1).map(({ id, lat, lon }) =>
    feature("Point", [lon, lat], { size: Math.sqrt(stops[id] / most) }))));
  return busiest;
}
