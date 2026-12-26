// The Settings drawer: everything that can be customised, in one place.
//
// The server sends the list of settings (transit/settings.py), and this builds a row for
// each. Some belong to the plan and are saved with it. The others belong to the location.

import * as api from "./api.js";
import * as demand from "./demand.js";
import { drawGarage } from "./garage.js";
import { change, network, onPlanChange, plan, reload, run } from "./plan.js";
import { isOpen, onScreenChange } from "./screen.js";
import { byId, euros, inputBox, redraw, showStatus, smallButton, textSpan } from "./ui.js";

let adjustable = [];        // every setting the server knows about
let placeChanges = null;    // the numbers changed for this location: id -> value
let locationName = "";
let page = "custom";        // or "advanced" or "garage"

export const setAdjustable = (settings) => { adjustable = settings; };

export function setLocation(name) {
  locationName = name;
  placeChanges = null;
}

async function show() {
  if (!isOpen("settings") || !plan.answer) return;
  const { locationId } = plan;
  try {
    if (!placeChanges) {
      const { changed } = await api.getPlaceSettings(locationId);
      if (locationId !== plan.locationId) return;
      placeChanges = changed;
    }
    if (page === "custom") await demand.load();         // its sliders are on this page
  } catch (error) {
    showStatus(error.message, "warning");
    return;
  }
  draw();
}

function draw() {
  if (!isOpen("settings") || !plan.answer || !placeChanges) return;
  for (const button of document.querySelectorAll("#settings-page button")) {
    button.setAttribute("aria-pressed", button.value === page);
  }
  byId("garage").hidden = page !== "garage";
  byId("settings-lists").hidden = page === "garage";
  byId("flows-block").hidden = page !== "custom";
  byId("fitted-warning").hidden = page === "garage" || !adjustable.some(({ id, fitted }) => fitted && id in placeChanges);
  if (page === "garage") return drawGarage();

  byId("plan-settings-title").textContent = `Only for ${network().name}`;
  byId("place-settings-title").textContent = `For every plan in ${locationName}`;
  fill("plan", network().settings);
  fill("place", placeChanges);
}

function fill(belongsTo, changes) {
  const shown = adjustable.filter((setting) => setting.belongs_to === belongsTo && setting.advanced === (page === "advanced"));
  const list = byId(`${belongsTo}-settings`);
  redraw(list, () => list.replaceChildren(...shown.map((setting) => row(setting, changes))));
}

const savers = { plan: changePlan, place: changePlace };

function row(setting, changes) {
  const { id, label, hint, unit, belongs_to, choices, least, most, step } = setting;
  const value = changes[id] ?? setting.default;
  const shown = (amount) => (unit.startsWith("€") && step < 1 ? amount.toFixed(2) : amount);
  const set = (wanted) => savers[belongs_to](id, wanted);
  const box = document.createElement("div");
  box.className = "setting";
  const name = Object.assign(document.createElement(choices.length ? "span" : "label"), { textContent: label, className: "label", id: `label-${id}` });
  const control = document.createElement("div");

  if (choices.length) {
    control.className = "switch";
    control.setAttribute("role", "group");
    control.setAttribute("aria-labelledby", name.id);
    control.append(...choices.map(([amount, text]) => {
      const button = smallButton(text, () => set(amount));
      button.id = `set-${id}-${amount}`;
      button.setAttribute("aria-pressed", amount === value);
      return button;
    }));
  } else {
    control.className = "amount";
    const input = inputBox({ type: "number", id: `set-${id}`, min: least, max: most, step, value: shown(value) }, (text, target) => {
      const wanted = text === "" ? setting.default : Math.min(most, Math.max(least, Number(text)));
      target.value = shown(wanted);
      set(wanted);
    });
    name.htmlFor = input.id;
    control.append(input, textSpan(unit));
  }
  box.append(name, control);
  if (id in changes) {
    const usual = choices.find(([amount]) => amount === setting.default)?.[1]
      ?? (unit === "€" ? euros(setting.default, 2) : `${setting.default}${unit.startsWith("%") ? "%" : ""}`);
    const reset = smallButton("Reset", () => set(setting.default));
    reset.className = "link";
    reset.setAttribute("aria-label", `Reset ${label}`);
    const note = document.createElement("p");
    note.className = "changed";
    note.append(`Changed. The usual value is ${usual}. `, reset);
    box.append(note);
  }
  if (hint) box.append(Object.assign(document.createElement("p"), { className: "hint", textContent: hint }));
  return box;
}

function changePlan(id, value) {
  run(() => change((copy) => { copy.settings[id] = value; }));      // the server removes it if it is the usual value
}

function changePlace(id, value) {
  run(async () => {
    const { locationId } = plan;
    const { changed } = await api.changePlaceSettings(locationId, { changed: { ...placeChanges, [id]: value } });
    if (locationId !== plan.locationId) return;
    placeChanges = changed;
    demand.forget();            // the number of people may be different now
    await reload();
  });
}

for (const button of document.querySelectorAll("#settings-page button")) {
  button.addEventListener("click", () => {
    page = button.value;
    show();
  });
}
onPlanChange(show);
onScreenChange((now, before) => { if (now.drawer !== before.drawer) show(); });
