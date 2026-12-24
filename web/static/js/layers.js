// The name, colour and order of everything that can be shown on the map.
// Later entries are drawn on top of earlier ones.

const MAIN_ROADS = /^(motorway|trunk|primary|secondary|tertiary|busway)/;

export const ROAD_LAYERS = [
  { id: "minor", label: "Minor roads", color: "#a9b5bc", width: 2, includes: (road) => !MAIN_ROADS.test(road.kind) },
  { id: "main", label: "Main roads", color: "#4c5d68", width: 4, includes: (road) => MAIN_ROADS.test(road.kind) },
  { id: "one-way", label: "One-way streets", color: "#e0457b", width: 2.5, includes: (road) => road.one_way },
];

// size is the radius of the dot in metres, so dots grow as you zoom in
export const PLACE_LAYERS = [
  { id: "unknown", label: "Not described", color: "#b3a9a0", size: 6 },
  { id: "home", label: "Homes", color: "#c79a6b", size: 6 },
  { id: "industry", label: "Industry", color: "#7d5ba6", size: 14 },
  { id: "office", label: "Offices", color: "#0f8b8d", size: 12 },
  { id: "shop", label: "Shops", color: "#e8871e", size: 12 },
  { id: "leisure", label: "Food and leisure", color: "#5a9e2f", size: 12 },
  { id: "health", label: "Health", color: "#d1322d", size: 16 },
  { id: "education", label: "Education", color: "#1a5fb4", size: 18 },
];
