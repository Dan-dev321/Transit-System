// Small helpers shared by the parts of the panel.

export const byId = (id) => document.getElementById(id);
export const inKm = (metres) => `${(metres / 1000).toFixed(1)} km`;

// Rough guesses shouldn't look exact, so 12,345 is shown as 12,300.
export function roughly(number) {
  const size = number >= 1000 ? 100 : number >= 100 ? 10 : 1;
  return (Math.round(number / size) * size).toLocaleString();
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

// ---------------------------------------------------------------- messages and waiting

let busy = false;       // true while waiting for the server
export const isBusy = () => busy;

// Run a slow task with the buttons switched off. The task can return a
// message to finish with, or { message, style }.
export async function waitFor(message, task) {
  setBusy(true);
  showStatus(message);
  byId("status").scrollIntoView({ block: "nearest" });
  try {
    const result = await task();
    if (result !== undefined) showStatus(result.message ?? result, result.style);
  } catch (error) {
    showStatus(error.message, "warning");
  } finally {
    setBusy(false);
    byId("status").scrollIntoView({ block: "nearest" });
  }
}

function setBusy(value) {
  busy = value;
  document.querySelectorAll(".panel button, #new-location input").forEach((control) => { control.disabled = value; });
}

export function showStatus(message, style = "") {
  byId("status").textContent = message;
  byId("status").className = style;
  byId("status").hidden = !message;
}
