// The names and colours of everything that can be switched on and off.

// "color" fills buildings and "edge" outlines them. The colours also differ in how
// light they are, so they can be told apart without relying on red against green.
// "layers" are the names of the map layers in map.js that belong to a switch.
// They are listed from least to most important: where names overlap, later ones win.
export const CATEGORIES = [
  { id: "unknown", label: "Unknown purpose", color: "#d3d5d4", edge: "#a9adad" },
  { id: "home", label: "Neighbourhoods", color: "#e6d5bd", edge: "#bfa684", layers: ["neighbourhoods", "neighbourhood-edges", "homes", "homes-3d"] },
  { id: "industry", label: "Industry", color: "#a99ab8", edge: "#7a6a8c" },
  { id: "office", label: "Offices", color: "#8fa3cf", edge: "#5a70a3" },
  { id: "shop", label: "Shops", color: "#f2ab3c", edge: "#b97508" },
  { id: "leisure", label: "Food and leisure", color: "#58b09c", edge: "#2a7a68" },
  { id: "health", label: "Health", color: "#cf4a77", edge: "#96234b" },
  { id: "education", label: "Education", color: "#2f6fbd", edge: "#184a87" },
  { id: "transport", label: "Stations", color: "#46545e", edge: "#1b2a33" },
];

export const OVERLAYS = [
  { id: "street-names", label: "Street names", layers: ["main-street-names", "minor-street-names"] },
  { id: "stops", label: "Existing stops", layers: ["bus-stops", "stations"] },
  { id: "one-way", label: "One-way streets", layers: ["one-way"], startsHidden: true },
];

const MAIN_ROADS = /^(motorway|trunk|primary|secondary|tertiary|busway)/;
export const isMainRoad = (road) => MAIN_ROADS.test(road.kind);
