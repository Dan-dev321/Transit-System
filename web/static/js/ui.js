// Small helpers shared by the parts of the panel.

import { symbol } from "./symbols.js";

export const byId = (id) => document.getElementById(id);
export const inKm = (metres) => `${(metres / 1000).toFixed(1)} km`;

// Rough guesses shouldn't look exact, so 12,345 is shown as 12,300.
export function roughly(number) {
  const size = number >= 1000 ? 100 : number >= 100 ? 10 : 1;
  return (Math.round(number / size) * size).toLocaleString();
}

export const euros = (value, decimals = 0) => `€${value.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}`;
// Building costs, which are in millions.
export const millions = (value) => (value >= 1000 ? `€${(value / 1000).toFixed(2)} billion` : `€${value >= 100 ? Math.round(value) : value.toFixed(1)} million`);

// Money that can go either way, with a real minus sign.
export const balance = (value) => `${value < 0 ? "−" : ""}${euros(Math.abs(value))}`;
export const km = (metres) => `${(metres / 1000).toFixed(1)} km`;
export const count = (number, word) => `${number.toLocaleString()} ${word}${number === 1 ? "" : "s"}`;

// Minutes after midnight, to and from text such as "08:30".
export const clock = (minutes) => `${String(Math.floor(minutes / 60) % 24).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
export const minutesOf = (text) => {
  const [hours, minutes] = text.split(":").map(Number);
  return hours * 60 + minutes;
};

// "1 bus" or "4 buses", using the words for that kind of transport.
export function vehicles(modes, { mode }, number) {
  const words = modes.find(({ id }) => id === mode);
  return `${number} ${number === 1 ? words.vehicle : words.vehicles}`;
}

export function textSpan(text) {
  const span = document.createElement("span");
  span.textContent = text;    // textContent, not innerHTML, so names can't run as code
  return span;
}

export function smallButton(text, action) {
  const button = Object.assign(document.createElement("button"), { type: "button", textContent: text });
  button.addEventListener("click", action);
  return button;
}

// A button for removing something. With `text`, there are words beside the bin.
export function binButton(label, action, text = "") {
  const button = smallButton(text, action);
  button.className = `${text ? "" : "icon "}bin`;
  button.title = label;
  button.setAttribute("aria-label", label);
  button.prepend(symbol("bin"));
  return button;
}

// The most important figures, large and side by side: tiles([["412", "passengers"]]).
export const tiles = (rows) => rows.map(([value, label]) => {
  const tile = document.createElement("p");
  tile.append(Object.assign(document.createElement("strong"), { textContent: value }), textSpan(label));
  return tile;
});

// A bar for each hour of the day. `describe(value, hour)` is shown when pointing at one. With
// `full`, a line shows where that is.
export function hourBars(values, { color, describe, full = 0 }) {
  const top = Math.max(...values, full * 1.15, 1), chart = document.createElement("div");
  chart.className = "hour-bars";
  const bars = document.createElement("div");
  bars.append(...values.map((value, hour) => {
    const bar = document.createElement("div"), fill = document.createElement("i");
    bar.title = `${clock(hour * 60)} to ${clock(hour * 60 + 60)}: ${describe(value, hour)}`;
    fill.style.cssText = `height: ${100 * value / top}%; background: ${color}`;
    bar.append(fill);
    return bar;
  }));
  if (full) {
    const line = Object.assign(textSpan(full === 100 ? "Full" : `Full at ${full}`), { className: "full" });
    line.style.bottom = `${100 * full / top}%`;
    bars.append(line);
  }
  const labels = document.createElement("div");
  labels.className = "hour-labels";
  labels.setAttribute("aria-hidden", "true");
  labels.append(...["00:00", "06:00", "12:00", "18:00", "24:00"].map(textSpan));
  const busiest = values.indexOf(Math.max(...values));
  chart.setAttribute("role", "img");
  chart.setAttribute("aria-label", `Busiest at ${clock(busiest * 60)}: ${describe(values[busiest], busiest)}`);
  chart.append(bars, labels);
  return chart;
}

// A route's name in its colour. With an action, it is a button.
export function badge({ name, color }, action) {
  const element = action ? smallButton(name, action) : textSpan(name);
  element.className = "badge";
  element.style.background = color;
  return element;
}

// A list of labels with a figure beside each: figures([["Average wait", "7 min"]]).
export function figures(rows) {
  const list = document.createElement("ul");
  list.className = "figures";
  list.append(...rows.map(([label, value]) => {
    const row = document.createElement("li");
    row.append(textSpan(label), textSpan(value));
    return row;
  }));
  return list;
}

// Redraw part of the page without disturbing somebody who is typing in it. Boxes that use
// this keep the last value that was saved in data-saved.
export function redraw(container, draw) {
  const active = container.contains(document.activeElement) ? document.activeElement : null;
  if (active?.matches("input") && active.value !== active.dataset.saved) return;
  draw();
  if (active?.id) byId(active.id)?.focus({ preventScroll: true });
}

// A box whose value is sent to save(text) when it is changed.
export function inputBox(options, save) {
  const input = Object.assign(document.createElement("input"), options);
  input.dataset.saved = input.value;
  input.addEventListener("change", () => {
    save(input.value, input);
    input.dataset.saved = input.value;
  });
  return input;
}

// ---------------------------------------------------------------- messages and waiting

let busy = false;       // true while waiting for the server
export const isBusy = () => busy;

// Run a slow task with the buttons switched off. The task can return a
// message to finish with, or { message, style }.
export async function waitFor(message, task) {
  setBusy(true);
  showStatus(message);
  try {
    const result = await task();
    setBusy(false);
    if (result !== undefined) showStatus(result.message ?? result, result.style);
  } catch (error) {
    showStatus(error.message, "warning");
  } finally {
    setBusy(false);
  }
}

function setBusy(value) {
  busy = value;
  byId("controls").inert = value;       // nothing can be pressed or typed in
}

const MESSAGE_LASTS_MS = 7000;
let timer;

// Warnings stay until something else happens or they are closed. Other messages go away.
export function showStatus(message, style = "") {
  clearTimeout(timer);
  byId("status-text").textContent = message;
  byId("status").className = style;
  byId("status").hidden = !message;
  if (message && style !== "warning" && !busy) timer = setTimeout(() => showStatus(""), MESSAGE_LASTS_MS);
}
byId("close-status").addEventListener("click", () => showStatus(""));
