// Draws a network: its routes, its stops, and the stops that exist in real life.

import { maplibreMap as map, onNetworkEvent } from "./map.js";

const INK = "#1b2a33";
const EMPTY = { type: "FeatureCollection", features: [] };
const SOURCES = ["routes", "route-legs", "detours", "real-stops", "network-stops"];

const collection = (features) => ({ type: "FeatureCollection", features });
const feature = (type, coordinates, properties) => ({ type: "Feature", properties, geometry: { type, coordinates } });
const flip = ([lat, lon]) => [lon, lat];
const byZoom = (...stops) => ["interpolate", ["exponential", 1.5], ["zoom"], ...stops];

export function addNetworkLayers() {
  for (const id of SOURCES) map.addSource(id, { type: "geojson", data: EMPTY });
  const add = (id, type, source, options, before = "landmarks-1") => map.addLayer({ id, type, source, ...options }, before);
  const onTop = "new-area-fill";      // above the landmarks, so that stops are never covered

  add("real-stops", "circle", "real-stops", { minzoom: 13, paint: {
    "circle-radius": byZoom(13, 2.5, 17, 6), "circle-color": "#8d989e", "circle-stroke-color": "white", "circle-stroke-width": 1.5,
  } });

  // Routes sharing a road are moved apart by their "side": 0 is the middle, 1 and -1 are next to it.
  const width = [11, 2.5, 14, 4.5, 17, 9];
  const beside = byZoom(...width.map((value, i) => (i % 2 ? ["*", ["get", "side"], value * 1.15] : value)));
  const line = (color, extra) => ({
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": color, "line-offset": beside, "line-opacity": ["case", ["get", "faded"], 0.25, 1],
      "line-width": byZoom(...width.map((value, i) => (i % 2 ? value + extra : value))) },
  });
  add("route-edges", "line", "routes", line("white", 2.5));
  add("routes", "line", "routes", line(["get", "color"], 0));
  add("route-arrows", "symbol", "routes", { filter: ["!", ["get", "both_ways"]], minzoom: 13.5, layout: {
    "symbol-placement": "line", "symbol-spacing": 70, "text-field": ["case", ["get", "backwards"], "‹", "›"],
    "text-font": ["Overpass"], "text-size": 20, "text-keep-upright": false, "text-allow-overlap": true, "text-ignore-placement": true, "text-offset": [0, -0.05],
  }, paint: { "text-color": INK, "text-halo-color": "white", "text-halo-width": 0.8 } });

  // An invisible wide line over the route being edited, so that it is easy to grab.
  add("route-legs", "line", "route-legs", { paint: { "line-width": 18, "line-opacity": 0 } });
  add("detours", "circle", "detours", { paint: {
    "circle-radius": 6, "circle-color": ["get", "color"], "circle-stroke-color": "white", "circle-stroke-width": 2.5,
  } }, onTop);
  // A stop shared by several routes is larger, so that places to change stand out.
  add("network-stops", "circle", "network-stops", { paint: {
    "circle-radius": byZoom(11, ["case", ["get", "shared"], 4, 2.5], 14, ["case", ["get", "shared"], 8, 5.5], 17, ["case", ["get", "shared"], 12, 9]),
    "circle-color": ["case", ["get", "selected"], "#ffcb1f", "white"], "circle-stroke-color": INK,
    "circle-stroke-width": ["case", ["get", "shared"], 3, 2], "circle-opacity": ["case", ["get", "faded"], 0.5, 1], "circle-stroke-opacity": ["case", ["get", "faded"], 0.35, 1],
  } }, onTop);
  add("network-stop-names", "symbol", "network-stops", { minzoom: 13, layout: {
    "text-field": ["get", "name"], "text-font": ["Overpass"], "text-size": 13, "text-max-width": 9,
    "text-variable-anchor": ["left", "right", "top", "bottom"], "text-radial-offset": 0.9, "text-justify": "auto",
    "symbol-sort-key": ["case", ["get", "shared"], 0, 1],
  }, paint: { "text-color": INK, "text-halo-color": "white", "text-halo-width": 1.8, "text-opacity": ["case", ["get", "faded"], 0.4, 1] } }, onTop);
}

// Draw everything. `editing` is the id of the route being changed, `highlighted` one that is
// only being looked at, and `stop` the id of the chosen stop.
export function drawNetwork({ network, lines, real_stops }, { editing, highlighted, stop }) {
  const routes = new Map(network.routes.map((route) => [route.id, route]));
  const edited = routes.get(editing), standsOut = edited ?? routes.get(highlighted);
  const set = (id, features) => map.getSource(id).setData(collection(features));

  // The route that stands out is drawn last, so it is on top.
  const ordered = [...lines].sort((a, b) => (a.route === standsOut?.id) - (b.route === standsOut?.id));
  set("routes", ordered.flatMap(({ route, side, pieces }) => pieces.map(({ points, both_ways, backwards }) =>
    feature("LineString", points.map(flip), {
      route, side, both_ways, backwards, color: routes.get(route).color, faded: Boolean(standsOut) && route !== standsOut.id,
    }))));
  set("route-legs", lines.filter(({ route }) => route === editing).flatMap(({ legs }) => legs.map(({ start, end, points }, leg) =>
    feature("LineString", points.map(flip), { leg, start, end }))));
  set("detours", (edited?.detours ?? []).flatMap(({ points }, detour) => points.map((point, number) =>
    feature("Point", flip(point), { detour, number, color: edited.color }))));

  const uses = (id) => network.routes.filter((route) => route.stops.includes(id)).length;
  set("network-stops", network.stops.map(({ id, name, lat, lon }) => feature("Point", [lon, lat], {
    id, name, shared: uses(id) > 1, selected: id === stop, faded: Boolean(standsOut) && !standsOut.stops.includes(id),
  })));
  set("real-stops", real_stops.map(({ name, lat, lon }) => feature("Point", [lon, lat], { name })));
}

export function clearNetwork() {
  for (const id of SOURCES) map.getSource(id).setData(EMPTY);
}

// ---------------------------------------------------------------- clicking and dragging

const HANDLES = ["network-stops", "detours", "route-legs"];

// What is under the pointer, looking a few pixels around it to make small things easier to hit.
function hit({ x, y }, layers) {
  const box = [[x - 5, y - 5], [x + 5, y + 5]];
  for (const layer of layers) {
    const [found] = map.queryRenderedFeatures(box, { layers: [layer] });
    if (found) return { layer, ...found.properties };
  }
  return null;
}

// actions: click(what, point) and drop(what, point), where `what` is null for empty ground.
// canDrag() says whether things can be moved at the moment.
// isVehicle(point) says whether there is a vehicle there.
export function onNetworkPointer({ click, drop, canDrag, isVehicle }) {
  onNetworkEvent("click", (event) => click(hit(event.point, [...HANDLES, "routes"]), toPoint(event), event.point));

  onNetworkEvent("mousemove", ({ point }) => {
    map.getCanvas().style.cursor = canDrag() ? (hit(point, HANDLES) ? "grab" : "")
      : isVehicle(point) || hit(point, ["network-stops", "routes"]) ? "pointer" : "";
  });

  for (const [press, move, release] of [["mousedown", "mousemove", "mouseup"], ["touchstart", "touchmove", "touchend"]]) {
    onNetworkEvent(press, (event) => {
      if (!canDrag() || event.points?.length > 1) return;       // two fingers are zooming
      const what = hit(event.point, HANDLES);
      if (!what) return;
      event.preventDefault();                     // move this, not the map
      const start = event.point;
      let last = null;
      const follow = (now) => {
        if (!last && now.point.dist(start) < 5) return;     // a click, not a drag
        last = now;
        showMarker(now.lngLat);
      };
      map.on(move, follow);
      map.once(release, () => {
        map.off(move, follow);
        hideMarker();
        if (last) drop(what, toPoint(last));
      });
    });
  }
}

const toPoint = ({ lngLat }) => ({ lat: lngLat.lat, lon: lngLat.lng });

// A ring that follows the pointer while something is being dragged.
function showMarker({ lng, lat }) {
  if (!map.getSource("dragging")) {
    map.addSource("dragging", { type: "geojson", data: EMPTY });
    map.addLayer({ id: "dragging", type: "circle", source: "dragging", paint: {
      "circle-radius": 10, "circle-color": "#ffcb1f", "circle-opacity": 0.7, "circle-stroke-color": INK, "circle-stroke-width": 2.5,
    } });
  }
  map.getSource("dragging").setData(feature("Point", [lng, lat], {}));
}

function hideMarker() {
  map.getSource("dragging")?.setData(EMPTY);
}
