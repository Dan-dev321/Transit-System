// Turns a location from the server into GeoJSON, the format the map library reads.
// The server writes points as [latitude, longitude]; GeoJSON wants the reverse.

import { CATEGORIES, isMainRoad } from "./layers.js";

const LINES = ["river", "railway", "tramway", "walkway"];
const METRES_PER_DEGREE = 111195;
const flip = ([lat, lon]) => [lon, lat];

const collection = (features) => ({ type: "FeatureCollection", features });
const feature = (type, coordinates, properties = {}) => (
  { type: "Feature", properties, geometry: { type, coordinates } });

export function roadFeatures(location) {
  return collection(location.roads.map((road) => feature("LineString", road.points.map(flip),
    { main: isMainRoad(road), one_way: road.one_way, name: road.name })));
}

// Areas and lines go to separate map sources, because they are drawn differently.
export function areaFeatures(location) {
  return collection(location.scenery.filter(({ kind }) => !LINES.includes(kind))
    .map(({ kind, shapes }) => feature("Polygon", shapes.map((shape) => shape.map(flip)), { kind })));
}

export function lineFeatures(location) {
  return collection(location.scenery.filter(({ kind }) => LINES.includes(kind))
    .map(({ kind, shapes }) => feature("LineString", shapes[0].map(flip), { kind })));
}

// The outline around each neighbourhood, for when the map is zoomed out.
export function neighbourhoodFeatures(location) {
  return collection(location.neighbourhoods.flatMap(({ shapes, name, homes }) =>
    shapes.map((shape) => feature("Polygon", [shape.map(flip)], { category: "home", name, homes }))));
}

// How tall each kind of building usually is, in storeys, for those that don't say.
const USUAL_LEVELS = { shop: 2, office: 3, industry: 2, leisure: 2, health: 3, education: 2, transport: 1, unknown: 1.5 };
const STOREY_M = 3.2, HOME_M = 6.5;

// Every home, for when it is zoomed in. They carry no information of their own.
export function homeFeatures(location) {
  return collection(location.neighbourhoods.flatMap(({ home_outlines }) =>
    home_outlines.map((outline) => feature("Polygon", [outline.map(flip)], { height: HOME_M }))));
}

// Buildings, and the grounds of places such as parks and schools.
export function shapeFeatures(location) {
  return collection(location.places.filter((place) => place.outline)
    .map((place) => feature("Polygon", [place.outline.map(flip)],
      { category: place.category, grounds: !place.is_building, park: place.tag === "leisure=park",
        height: STOREY_M * (place.levels ?? USUAL_LEVELS[place.category] ?? 2) })));
}

// Named places.
export function nameFeatures(location) {
  const importance = new Map(CATEGORIES.map(({ id }, index) => [id, index]));
  // A school's buildings often repeat the school's own name. Once is enough.
  const landmarks = new Set(location.places.filter((place) => place.landmark).map((place) => place.name));
  const isRepeat = (place) => !place.landmark && landmarks.has(place.name);

  return collection(location.places
    .filter((place) => place.name && !isRepeat(place))
    .map(({ name, category, lat, lon, landmark }) => feature("Point", [lon, lat],
      { name, category, landmark: landmark ?? 3, importance: importance.get(category) })));
}

export function stopFeatures(location) {
  // A tram stop is mapped once for each platform, so only the first shows its name.
  const named = new Set();
  return collection(location.stops.map(({ lat, lon, kind, name }) => {
    const label = named.has(name) ? "" : name;
    named.add(name);
    return feature("Point", [lon, lat], { kind, name: label });
  }));
}

export function circleFeature(circle) {
  return feature("Polygon", [circlePoints(circle)]);
}

// Everything except the circle: a sheet covering the world with a round hole in it.
export function outsideFeature(circle) {
  const world = [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]];
  return feature("Polygon", [world, circlePoints(circle)]);
}

function circlePoints({ lat, lon, radius_m }) {
  const [latStep, lonStep] = degreesFor(radius_m, lat);
  return Array.from({ length: 181 }, (_, i) => {
    const angle = (i % 180) * 2 * Math.PI / 180;
    return [lon + lonStep * Math.cos(angle), lat + latStep * Math.sin(angle)];
  });
}

export function circleBounds({ lat, lon, radius_m }, scale = 1) {
  const [latStep, lonStep] = degreesFor(radius_m * scale, lat);
  return [[lon - lonStep, Math.max(-85, lat - latStep)], [lon + lonStep, Math.min(85, lat + latStep)]];
}

function degreesFor(metres, lat) {
  const latStep = metres / METRES_PER_DEGREE;
  return [latStep, latStep / Math.cos(lat * Math.PI / 180)];
}
