// The Settings drawer: everything that can be customised, in one place.
//
// The server sends the list of settings (transit/settings.py), and this builds a row for
// each. Some belong to the plan and are saved with it. The others belong to the location.

import * as api from "./api.js";
import * as demand from "./demand.js";
import { drawGarage } from "./garage.js";
import { change, network, onPlanChange, plan, reload, run } from "./plan.js";
import { isOpen, onScreenChange } from "./screen.js";
import { visualRows } from "./visuals.js";
import { byId, euros, inputBox, redraw, showStatus, smallButton, textSpan } from "./ui.js";

let adjustable = [];        // every setting the server knows about
let placeChanges = null;    // the numbers changed for this location: id -> value
let locationName = "";
let page = "everyday";      // or "advanced", "garage" or "everything"
const opened = new Set();   // the dropdowns that are open on the Advanced page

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
    if (page !== "garage") await demand.load();         // its sliders are on these pages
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
  const isGarage = page === "garage", isWide = page === "everything";
  byId("garage").hidden = !isGarage;
  byId("settings-lists").hidden = isGarage;
  byId("settings-page").hidden = isWide;
  byId("everything-top").hidden = !isWide;
  byId("all-settings").hidden = isWide || isGarage;
  byId("settings").classList.toggle("wide", isWide);
  byId("fitted-warning").hidden = isGarage || !adjustable.some(({ id, fitted }) => fitted && id in placeChanges);
  if (isGarage) return drawGarage();

  const list = byId("settings-rows"), flows = byId("flows-block");
  redraw(list, () => {
    list.after(flows);                      // keep it out of the way while the rest is replaced
    list.replaceChildren(...{ everyday: drawEveryday, advanced: drawAdvanced, everything: drawEverything }[page]());
    flows.hidden = page === "everyday";
    list.querySelector("[data-flows]")?.append(flows);
  });
  find();
}

const changesTo = ({ belongs_to }) => (belongs_to === "plan" ? network().settings : placeChanges);
const title = (text) => Object.assign(document.createElement("h2"), { textContent: text });

// The few that most people will want.
function drawEveryday() {
  const rows = (belongsTo) => adjustable.filter((setting) => setting.belongs_to === belongsTo && setting.page === "everyday").map(row);
  return [title(`Only for ${network().name}`), ...rows("plan"), title(`For every plan in ${locationName}`), ...rows("place")];
}

// Dropdowns for the parts that are most often changed: prices, costs, visitors and visuals.
function drawAdvanced() {
  const groups = [...new Set(adjustable.filter((setting) => setting.page === "advanced").map(({ group }) => group))];
  const visitors = dropdown("Visitors and commuters", "", []);
  visitors.lastChild.dataset.flows = "";
  return [
    ...groups.map((group) => {
      const settings = adjustable.filter((setting) => setting.group === group && setting.page !== "everything");
      const changed = changedIn(settings);
      return dropdown(group, changed.length ? `${changed.length} changed` : "", contentOf(group, settings));
    }),
    visitors,
    dropdown("Visuals and speed", "", visualRows(draw)),
  ];
}

// All of them at once, in columns.
function drawEverything() {
  const section = (name, content) => {
    const box = document.createElement("section");
    box.append(title(name), ...content);
    return box;
  };
  const visitors = section("Visitors and commuters", []);
  visitors.dataset.flows = "";
  return [
    ...[...new Set(adjustable.map(({ group }) => group))].map((group) =>
      section(group, contentOf(group, adjustable.filter((setting) => setting.group === group)))),
    visitors,
    section("Visuals and speed", visualRows(draw)),
  ];
}

const changedIn = (settings) => settings.filter((setting) => setting.id in changesTo(setting));

function contentOf(group, settings) {
  const content = settings.map(row), changed = changedIn(settings);
  if (group === "Running costs") content.push(smallButton("Costs of each vehicle", () => open("garage")));
  if (changed.length > 1) content.push(resetAll(changed));
  return content;
}

// Hide whatever doesn't match the search box on the Everything page.
function find() {
  const wanted = page === "everything" ? byId("settings-search").value.trim().toLowerCase() : "";
  for (const section of document.querySelectorAll("#settings-rows > section")) {
    const inTitle = section.querySelector("h2").textContent.toLowerCase().includes(wanted);
    let found = 0;
    for (const box of section.querySelectorAll(".setting, fieldset")) {
      if (box.id === "flows-block") continue;
      box.hidden = !inTitle && !box.textContent.toLowerCase().includes(wanted);
      found += !box.hidden;
    }
    section.hidden = !inTitle && !found;
  }
}
byId("settings-search").addEventListener("input", find);

function dropdown(name, note, content) {
  const box = document.createElement("details");
  box.className = "group";
  box.open = opened.has(name);
  box.addEventListener("toggle", () => { if (box.open) opened.add(name); else opened.delete(name); });
  const summary = document.createElement("summary");
  summary.append(textSpan(name), textSpan(note));
  const inside = document.createElement("div");
  inside.append(...content);
  box.append(summary, inside);
  return box;
}

function resetAll(changed) {
  return smallButton(`Reset all ${changed.length}`, () => {
    for (const belongsTo of ["plan", "place"]) {
      const usual = Object.fromEntries(changed.filter((setting) => setting.belongs_to === belongsTo).map((setting) => [setting.id, setting.default]));
      if (Object.keys(usual).length) savers[belongsTo](usual);
    }
  });
}

const savers = { plan: changePlan, place: changePlace };

function row(setting) {
  const changes = changesTo(setting);
  const { id, label, hint, unit, belongs_to, choices, least, most, step } = setting;
  const value = changes[id] ?? setting.default;
  const shown = (amount) => (unit.startsWith("€") && step < 1 ? amount.toFixed(2) : amount);
  const set = (wanted) => savers[belongs_to]({ [id]: wanted });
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
  // On the Everyday page, the headings already say this.
  const whose = page !== "everyday" ? (belongs_to === "plan" ? `Only for ${network().name}.` : `For every plan in ${locationName}.`) : "";
  if (hint || whose) box.append(Object.assign(document.createElement("p"), { className: "hint", textContent: `${hint} ${whose}`.trim() }));
  return box;
}

function changePlan(values) {
  run(() => change((copy) => Object.assign(copy.settings, values)));      // the server removes any that are the usual value
}

function changePlace(values) {
  run(async () => {
    const { locationId } = plan;
    const { changed } = await api.changePlaceSettings(locationId, { changed: { ...placeChanges, ...values } });
    if (locationId !== plan.locationId) return;
    placeChanges = changed;
    demand.forget();            // the number of people may be different now
    await reload();
  });
}

function open(wanted) {
  page = wanted;
  byId("settings").scrollTop = 0;
  show();
}

for (const button of document.querySelectorAll("#settings-page button")) button.addEventListener("click", () => open(button.value));
byId("all-settings").addEventListener("click", () => open("everything"));
byId("less-settings").addEventListener("click", () => open("advanced"));
onPlanChange(show);
onScreenChange((now, before) => { if (now.drawer !== before.drawer) show(); });
