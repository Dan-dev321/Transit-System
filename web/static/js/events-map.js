// Marks where events are held, and where people park for them.

import { maplibreMap as map } from "./map.js";

const EMPTY = { type: "FeatureCollection", features: [] };

export function addEventLayers() {
  map.addSource("events", { type: "geojson", data: EMPTY });
  const isParking = ["==", ["get", "kind"], "parking"];
  map.addLayer({ id: "event-places", type: "circle", source: "events", paint: {
    "circle-radius": ["case", isParking, 9, 12], "circle-color": ["case", isParking, "#1f6fb5", "#ffcb1f"],
    "circle-stroke-color": "#1b2a33", "circle-stroke-width": 2.5,
  } }, "network-stops");
  map.addLayer({ id: "event-symbols", type: "symbol", source: "events", layout: {
    "text-field": ["case", isParking, "P", "★"], "text-font": ["Overpass"], "text-size": 14,
    "text-allow-overlap": true, "text-ignore-placement": true, "text-offset": [0, 0.08],
  }, paint: { "text-color": ["case", isParking, "white", "#1b2a33"] } });
  map.addLayer({ id: "event-names", type: "symbol", source: "events", layout: {
    "text-field": ["get", "name"], "text-font": ["Overpass"], "text-size": 14, "text-max-width": 10,
    "text-variable-anchor": ["left", "right", "bottom", "top"], "text-radial-offset": 1.2, "text-justify": "auto",
  }, paint: { "text-color": "#1b2a33", "text-halo-color": "#ffcb1f", "text-halo-width": 2 } });
}

export function drawEvents(events) {
  const point = ({ lat, lon }, kind, name) => ({ type: "Feature", properties: { kind, name }, geometry: { type: "Point", coordinates: [lon, lat] } });
  map.getSource("events").setData({ type: "FeatureCollection", features: events.filter(({ place }) => place).flatMap((event) => [
    point(event.place, "event", event.name),
    ...(event.park_and_ride ? [point(event.park_and_ride, "parking", `Park and ride: ${event.name}`)] : []),
  ]) });
}

export const showPlace = ({ lat, lon }) => map.easeTo({ center: [lon, lat], zoom: Math.max(map.getZoom(), 14) });
