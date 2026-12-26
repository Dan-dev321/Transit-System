// Small helpers shared by the parts of the panel.

export const byId = (id) => document.getElementById(id);
export const inKm = (metres) => `${(metres / 1000).toFixed(1)} km`;

// Rough guesses shouldn't look exact, so 12,345 is shown as 12,300.
export function roughly(number) {
  const size = number >= 1000 ? 100 : number >= 100 ? 10 : 1;
  return (Math.round(number / size) * size).toLocaleString();
}

export const euros = (value, decimals = 0) => `€${value.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}`;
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
