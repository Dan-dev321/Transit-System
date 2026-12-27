// Draws a network: its tracks, its routes, its stops, and the stops that exist in real life.

import { maplibreMap as map, onNetworkEvent } from "./map.js";

const INK = "#1b2a33";
const EMPTY = { type: "FeatureCollection", features: [] };
const SOURCES = ["obstacles", "tracks", "track-points", "routes", "route-legs", "detours", "real-stops", "network-stops"];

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

  // Tracks go under the routes that use them. Dashes mean a tunnel, and red that it is blocked.
  const isTunnel = ["==", ["get", "kind"], "tunnel"];
  const TRACK = "#5b6b75", RED = "#c4123a", isBlocked = ["get", "blocked"];
  add("obstacles", "fill", "obstacles", { paint: { "fill-color": RED, "fill-opacity": 0.75 } });
  const track = (color, width, extra = {}) => ({ layout: { "line-join": "round" }, paint: { "line-color": color, "line-width": byZoom(11, width * 0.5, 14, width, 17, width * 2), ...extra } });
  add("track-chosen", "line", "tracks", { filter: ["get", "chosen"], ...track("#ffcb1f", 13) });
  add("track-edges", "line", "tracks", track("white", 7));
  add("tracks", "line", "tracks", { filter: ["!", isTunnel], ...track(["case", isBlocked, RED, TRACK], 4) });
  add("track-sleepers", "line", "tracks", { filter: ["!", isTunnel], minzoom: 13, ...track("white", 1.6, { "line-dasharray": [1.6, 1.6] }) });
  add("tunnels", "line", "tracks", { filter: isTunnel, ...track(TRACK, 4, { "line-dasharray": [2.2, 1.2] }) });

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

  add("route-tunnels", "line", "routes", { filter: ["get", "tunnel"], layout: { "line-cap": "butt" }, paint: {
    "line-color": "white", "line-offset": beside, "line-opacity": ["case", ["get", "faded"], 0.25, 0.9], "line-dasharray": [2, 3], "line-width": byZoom(11, 0.8, 14, 1.6, 17, 3.5),
  } });

  // An invisible wide line over the route being edited, so that it is easy to grab.
  add("route-legs", "line", "route-legs", { paint: { "line-width": 18, "line-opacity": 0 } });
  add("track-grab", "line", "tracks", { paint: { "line-width": 20, "line-opacity": 0 } });
  // The points that a track curves through, and a faint one between each two that can be dragged
  // to add another.
  const dot = (filter, size, opacity) => ({ filter, paint: { "circle-radius": size, "circle-color": "#ffcb1f", "circle-opacity": opacity,
    "circle-stroke-color": INK, "circle-stroke-width": 2, "circle-stroke-opacity": opacity } });
  add("track-middles", "circle", "track-points", dot(["get", "is_middle"], 5, 0.55), onTop);
  add("track-points", "circle", "track-points", dot(["!", ["get", "is_middle"]], 7, 1), onTop);
  add("detours", "circle", "detours", { paint: {
    "circle-radius": 6, "circle-color": ["get", "color"], "circle-stroke-color": "white", "circle-stroke-width": 2.5,
  } }, onTop);
  // A stop shared by several routes is larger, so that places to change stand out.
  add("network-stops", "circle", "network-stops", { paint: {
    "circle-radius": byZoom(11, ["case", ["get", "shared"], 4, 2.5], 14, ["case", ["get", "shared"], 8, 5.5], 17, ["case", ["get", "shared"], 12, 9]),
    "circle-color": ["case", ["get", "selected"], "#ffcb1f", "white"], "circle-stroke-color": INK,
    "circle-stroke-width": ["case", ["get", "shared"], 3, 2], "circle-opacity": ["case", ["get", "faded"], 0.5, 1], "circle-stroke-opacity": ["case", ["get", "faded"], 0.35, 1],
  } }, onTop);
  add("station-dots", "circle", "network-stops", { filter: ["get", "station"], paint: {
    "circle-radius": byZoom(11, 1.3, 14, 2.6, 17, 4.5), "circle-color": INK, "circle-opacity": ["case", ["get", "faded"], 0.35, 1],
  } }, onTop);
  add("network-stop-names", "symbol", "network-stops", { minzoom: 13, layout: {
    "text-field": ["get", "name"], "text-font": ["Overpass"], "text-size": 13, "text-max-width": 9,
    "text-variable-anchor": ["left", "right", "top", "bottom"], "text-radial-offset": 0.9, "text-justify": "auto",
    "symbol-sort-key": ["case", ["get", "shared"], 0, 1],
  }, paint: { "text-color": INK, "text-halo-color": "white", "text-halo-width": 1.8, "text-opacity": ["case", ["get", "faded"], 0.4, 1] } }, onTop);
}

// Draw everything. `editing` is the id of the route being changed, `highlighted` one that is
// only being looked at, and `stop` the id of the chosen stop. While tracks are being laid,
// `laying` says which is chosen, and the routes are out of the way.
export function drawNetwork({ network, lines, tracks, real_stops }, { editing, highlighted, stop, laying = null }) {
  const routes = new Map(network.routes.map((route) => [route.id, route]));
  const edited = routes.get(editing), standsOut = edited ?? routes.get(highlighted);
  const set = (id, features) => map.getSource(id).setData(collection(features));

  set("tracks", tracks.map(({ id, points, kind, problem }) =>
    feature("LineString", points.map(flip), { track: id, kind, blocked: problem !== "", chosen: laying?.track === id })));
  set("obstacles", !laying ? [] : tracks.flatMap(({ blocked_by }) => blocked_by.map((outline) => feature("Polygon", [outline.map(flip)], {}))));
  set("track-points", !laying ? [] : tracks.flatMap(({ id, middles }) => [
    ...middles.map((point, number) => feature("Point", flip(point), { track: id, number, is_middle: true })),
    ...network.tracks.find((track) => track.id === id).points.map((point, number) => feature("Point", flip(point), { track: id, number, is_middle: false }))]));

  // The route that stands out is drawn last, so it is on top.
  const ordered = [...lines].sort((a, b) => (a.route === standsOut?.id) - (b.route === standsOut?.id));
  set("routes", ordered.flatMap(({ route, side, pieces }) => pieces.map(({ points, both_ways, backwards, tunnel }) =>
    feature("LineString", points.map(flip), {
      route, side, both_ways, backwards, tunnel, color: routes.get(route).color, faded: Boolean(laying) || (Boolean(standsOut) && route !== standsOut.id),
    }))));
  set("route-legs", lines.filter(({ route, on_tracks }) => route === editing && !on_tracks).flatMap(({ legs }) => legs.map(({ start, end, points }, leg) =>
    feature("LineString", points.map(flip), { leg, start, end }))));
  set("detours", (edited?.detours ?? []).flatMap(({ points }, detour) => points.map((point, number) =>
    feature("Point", flip(point), { detour, number, color: edited.color }))));

  const uses = (id) => network.routes.filter((route) => route.stops.includes(id)).length;
  set("network-stops", network.stops.map(({ id, name, lat, lon, station }) => feature("Point", [lon, lat], {
    id, name, station, shared: uses(id) > 1, selected: id === stop, faded: laying ? !station : Boolean(standsOut) && !standsOut.stops.includes(id),
  })));
  set("real-stops", real_stops.map(({ name, lat, lon }) => feature("Point", [lon, lat], { name })));
}

export function clearNetwork() {
  for (const id of SOURCES) map.getSource(id).setData(EMPTY);
}

// ---------------------------------------------------------------- clicking and dragging

const HANDLES = ["network-stops", "detours", "route-legs"], TRACK_HANDLES = ["track-points", "network-stops", "track-middles", "track-grab"];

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
// isVehicle(point) says whether there is a vehicle there. isLaying() says whether tracks are
// being laid, when doubleClick(point) adds a station.
export function onNetworkPointer({ click, doubleClick, drop, canDrag, isVehicle, isLaying }) {
  const handles = () => (isLaying() ? TRACK_HANDLES : HANDLES);
  onNetworkEvent("click", (event) => click(hit(event.point, isLaying() ? TRACK_HANDLES : [...HANDLES, "routes"]), toPoint(event), event.point));
  onNetworkEvent("dblclick", (event) => {
    if (!isLaying()) return;
    event.preventDefault();             // this would usually zoom in
    doubleClick(toPoint(event));
  });

  onNetworkEvent("mousemove", ({ point }) => {
    map.getCanvas().style.cursor = canDrag() ? (hit(point, handles()) ? "grab" : "")
      : isVehicle(point) || hit(point, ["network-stops", "routes"]) ? "pointer" : "";
  });

  for (const [press, move, release] of [["mousedown", "mousemove", "mouseup"], ["touchstart", "touchmove", "touchend"]]) {
    onNetworkEvent(press, (event) => {
      if (!canDrag() || event.points?.length > 1) return;       // two fingers are zooming
      const what = hit(event.point, handles());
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
