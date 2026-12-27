// How much is drawn, for computers that find the map heavy going. These choices are kept in
// this browser and never change the results: everything is still worked out.

import { setDetail } from "./map.js";
import { smallButton, textSpan } from "./ui.js";

const PRESETS = {
  best: { frames: 60, people: 12, pictures: 1, buildings: 1, names: 1, sharpness: 2 },
  balanced: { frames: 30, people: 8, pictures: 1, buildings: 1, names: 1, sharpness: 1 },
  fastest: { frames: 15, people: 0, pictures: 0, buildings: 0, names: 0, sharpness: 1 },
};
const YES_NO = [[1, "Show"], [0, "Hide"]];
const CONTROLS = [
  { id: "frames", label: "Smoothness of movement", choices: [[60, "High"], [30, "Medium"], [15, "Low"]] },
  { id: "sharpness", label: "Sharpness on high-resolution screens", choices: [[2, "Full"], [1, "Reduced"]] },
  { id: "pictures", label: "Vehicles", choices: [[1, "Pictures"], [0, "Dots"]] },
  { id: "people", label: "Most people drawn at each stop", choices: [[30, "30"], [12, "12"], [8, "8"], [0, "None"]] },
  { id: "buildings", label: "Buildings behind the routes", choices: YES_NO },
  { id: "names", label: "Names of places and streets", choices: YES_NO },
  { id: "right", label: "Side of the road, in 3D", choices: [[0, "Left"], [1, "Right"]] },
];
const KEPT_AS = "transit-visuals";

export const visuals = { ...PRESETS.best, right: 0, ...read() };

// Browsers can refuse to store anything, so nothing here relies on it.
function read() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEPT_AS)) ?? {};
    return Object.fromEntries(CONTROLS.filter(({ id, choices }) => choices.some(([value]) => value === saved[id])).map(({ id }) => [id, saved[id]]));
  } catch {
    return {};
  }
}

function set(changes) {
  Object.assign(visuals, changes);
  try {
    localStorage.setItem(KEPT_AS, JSON.stringify(visuals));
  } catch { /* it still works until the page is closed */ }
  apply();
}

export function apply() {
  setDetail({ buildings: Boolean(visuals.buildings), names: Boolean(visuals.names),
    pixelRatio: Math.min(window.devicePixelRatio || 1, visuals.sharpness) });
}

// The rows for the Settings drawer. `redraw` is called after a change.
export function visualRows(redraw) {
  const matches = (preset) => Object.entries(preset).every(([id, value]) => visuals[id] === value);
  const row = (label, choices) => {
    const box = document.createElement("div");
    box.className = "setting";
    const group = document.createElement("div");
    group.className = "switch";
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", label);
    group.append(...choices.map(([text, isChosen, change]) => {
      const button = smallButton(text, () => {
        set(change);
        redraw();
      });
      button.id = `visual-${label}-${text}`;
      button.setAttribute("aria-pressed", isChosen);
      return button;
    }));
    box.append(Object.assign(textSpan(label), { className: "label" }), group);
    return box;
  };
  return [
    row("Quality", [["Best", "best"], ["Balanced", "balanced"], ["Fastest", "fastest"]].map(([text, id]) => [text, matches(PRESETS[id]), PRESETS[id]])),
    ...CONTROLS.map(({ id, label, choices }) => row(label, choices.map(([value, text]) => [text, visuals[id] === value, { [id]: value }]))),
    Object.assign(document.createElement("p"), { className: "hint", textContent: "Kept in this browser. They never change the results." }),
  ];
}
