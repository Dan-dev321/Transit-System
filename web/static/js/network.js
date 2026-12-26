// The "Routes" part of the panel: choosing a network, and drawing its routes.
//
// Every change follows the same steps: copy the network, change the copy, and send it to
// the server, which finds the way along the roads and sends everything back to be drawn.

import * as api from "./api.js";
import * as drawing from "./network-map.js";
import * as results from "./results.js";
import { byId, roughly, showStatus, smallButton, textSpan } from "./ui.js";

const COLORS = ["#c2321f", "#1f6fb5", "#2c8a3d", "#8a3fa0", "#c96a00", "#0d8a8a", "#b0286f", "#6b5a2e"];

let locationId;
let networkId = null;
let current = null;         // the last answer from the server: { network, lines, real_stops, modes }
let editing = null;         // id of the route being changed
let insertAfter = null;     // position in the route to add the next stop after, or null for the end
let selectedStop = null;    // id of the stop whose details are shown
let history = [];           // earlier versions of the network, for Undo

// ---------------------------------------------------------------- one change at a time

let queue = Promise.resolve();
let visit = 0;              // goes up each time a location is opened
let loadedOn = null;        // the visit that `current` belongs to

// Run changes in order, so that quick clicks can't overtake each other. A change that
// goes wrong must never stop the ones after it, so every error is dealt with here.
function run(task) {
  const wanted = visit;
  queue = queue.then(async () => {
    if (wanted !== visit) return;           // another location was opened since
    await task();
  }).catch(async (error) => {
    console.error(error);
    showStatus(error.message, "warning");
    if (wanted === visit) await showWhatIsSaved();
  });
  return queue;
}

// After a problem, go back to the network as it is on the server. If it has gone, open
// another one.
async function showWhatIsSaved() {
  try {
    current = await api.getNetwork(locationId, networkId);
    draw();
  } catch {
    networkId = null;
    await openFirst().catch((error) => console.error(error));
  }
}

// Change a copy of the network and save it.
async function change(edit) {
  const before = structuredClone(current.network);
  const network = structuredClone(before);
  edit(network);
  current = await api.saveNetwork(locationId, networkId, network);
  history.push(before);
  showStatus("");
  draw();
  results.refresh(networkId);
}

const changeRoute = (edit) => run(() => change((network) => edit(routeIn(network))));
const routeIn = (network) => network.routes.find((route) => route.id === editing);
const stopIn = (network, id) => network.stops.find((stop) => stop.id === id);

function undo() {
  run(async () => {
    if (!history.length) return;
    current = await api.saveNetwork(locationId, networkId, history.at(-1));
    history.pop();
    insertAfter = null;
    draw();
    results.refresh(networkId);
  });
}

// ---------------------------------------------------------------- networks

export function setLocation(id) {
  if (id !== locationId) networkId = null;
  locationId = id;
  visit += 1;
  forget();
}

function forget() {
  current = editing = insertAfter = selectedStop = null;
  history = [];
  drawing.clearNetwork();
  results.forget();
}

export function show() {
  return run(async () => {
    // A change that was still being saved when the location was replaced can leave the
    // old network behind, so check that this one was loaded since.
    if (!current || loadedOn !== visit) return openFirst();
    draw();
    results.refresh(networkId);         // the demand may have been changed on the People tab
  });
}

// Open the network that was open before, or else the first one, making one if needed.
async function openFirst() {
  let networks = await api.getNetworks(locationId);
  if (!networks.length) {
    await api.addNetwork(locationId, "Plan A");
    networks = await api.getNetworks(locationId);
  }
  await open(networks.some(({ id }) => id === networkId) ? networkId : networks[0].id, networks);
}

async function open(id, networks) {
  const openedOn = visit;
  forget();
  networkId = id;
  networks ??= await api.getNetworks(locationId);
  byId("network-choice").replaceChildren(...networks.map(({ id: value, name }) =>
    Object.assign(document.createElement("option"), { value, textContent: name, selected: value === id })));
  current = await api.getNetwork(locationId, id);
  loadedOn = openedOn;
  draw();
  results.refresh(networkId);
}

byId("network-choice").addEventListener("change", ({ target }) => run(() => open(target.value)));

byId("new-network").addEventListener("click", () => askName("Name of the new network", "", async (name) => {
  await open((await api.addNetwork(locationId, name)).id);
}));
byId("copy-network").addEventListener("click", () => askName("Name of the copy", `${current.network.name} copy`, async (name) => {
  await open((await api.addNetwork(locationId, name, networkId)).id);
}));
byId("rename-network").addEventListener("click", () => askName("New name", current.network.name, async (name) => {
  await change((network) => { network.name = name; });
  byId("network-choice").selectedOptions[0].textContent = name;
}));
byId("delete-network").addEventListener("click", () => ask(`Delete ${current.network.name} and all its routes?`, "Delete", async () => {
  await api.deleteNetwork(locationId, networkId);
  forget();
  networkId = null;
  show();
}));

// Show a small form under the network list. With no name wanted, it is just a question.
function ask(question, button, action, name) {
  const form = byId("network-form");
  const label = Object.assign(document.createElement("label"), { textContent: question });
  const row = Object.assign(document.createElement("div"), { className: "row" });
  const input = Object.assign(document.createElement("input"), { id: "network-name", value: name ?? "", maxLength: 60, required: true });
  const close = () => { form.hidden = true; };
  if (name !== undefined) {
    label.htmlFor = input.id;
    row.append(input);
  }
  row.append(Object.assign(document.createElement("button"), { textContent: button }), smallButton("Cancel", close));
  form.replaceChildren(label, row);
  form.hidden = false;
  form.onsubmit = (event) => {
    event.preventDefault();
    close();
    run(() => action(input.value.trim()));
  };
  form.querySelector("input, button").focus();
}
const askName = (question, name, action) => ask(question, "Save", action, name);

// ---------------------------------------------------------------- drawing the panel

function draw() {
  if (!current) return;
  // What was being edited may have just been deleted, by this change or by Undo.
  if (editing && !routeIn(current.network)) editing = null;
  if (!editing) insertAfter = null;
  if (selectedStop && !stopIn(current.network, selectedStop)) selectedStop = null;
  if (insertAfter !== null && insertAfter >= routeIn(current.network).stops.length) insertAfter = null;
  drawing.drawNetwork(current, editing, selectedStop);
  byId("undo").disabled = !history.length;
  byId("route-list-view").hidden = Boolean(editing);
  byId("route-editor").hidden = !editing;
  results.hideMap(Boolean(editing));
  if (editing) drawEditor();
  else drawRouteList();
  drawStop();
}

results.onResults(() => draw());

const lineOf = (id) => current.lines.find(({ route }) => route === id);
const modeOf = (route) => current.modes.find(({ id }) => id === route.mode);
const vehicles = (route, count) => `${count} ${count === 1 ? modeOf(route).vehicle : modeOf(route).vehicles}`;
const km = (metres) => `${(metres / 1000).toFixed(1)} km`;

function drawRouteList() {
  const { routes } = current.network;
  byId("route-list").replaceChildren(...routes.map((route) => {
    const line = lineOf(route.id);
    const item = document.createElement("li");
    const button = smallButton("", () => edit(route.id));
    const use = results.forRoute(route.id);
    const detail = route.stops.length < 2 ? "Not finished"
      : `Every ${route.every} min, ${vehicles(route, line.vehicles)}${use ? `, ${roughly(use.boardings)} passengers` : ""}`;
    button.append(badge(route), textSpan(detail));
    item.append(button);
    return item;
  }));
  byId("no-routes").hidden = routes.length > 0;
  const total = current.lines.reduce((sum, { vehicles: count }) => sum + count, 0);
  const shared = current.network.stops.filter(({ id }) => routes.filter((route) => route.stops.includes(id)).length > 1).length;
  byId("network-summary").textContent = routes.length
    ? `${count(routes.length, "route")}, ${count(current.network.stops.length, "stop")} (${shared} shared) and ${count(total, "vehicle")}.` : "";
}

const count = (number, word) => `${number.toLocaleString()} ${word}${number === 1 ? "" : "s"}`;

function badge(route) {
  const span = textSpan(route.name);
  span.className = "badge";
  span.style.background = route.color;
  return span;
}

// ---------------------------------------------------------------- editing a route

function edit(id) {
  editing = id;
  insertAfter = selectedStop = null;
  draw();
}

byId("undo").addEventListener("click", undo);
byId("done").addEventListener("click", () => edit(null));
byId("new-route").addEventListener("click", () => run(async () => {
  const { routes } = current.network;
  const numbers = routes.map(({ id }) => Number(id.slice(1)));
  const number = Math.max(0, ...numbers) + 1;
  const names = new Set(routes.map(({ name }) => name));
  let name = 1;
  while (names.has(String(name))) name += 1;
  const uses = (color) => routes.filter((route) => route.color === color).length;
  const color = COLORS.reduce((best, next) => (uses(next) < uses(best) ? next : best));
  await change((network) => network.routes.push({
    id: `r${number}`, name: String(name), color, mode: "bus", shape: "there_and_back",
    stops: [], detours: [], first: 360, last: 1380, every: 15,
  }));
  edit(`r${number}`);
}));
byId("delete-route").addEventListener("click", () => run(async () => {
  const deleted = editing;
  await change((network) => { network.routes = network.routes.filter(({ id }) => id !== deleted); });
  showStatus("Route deleted. Press Undo to bring it back.");
}));

function drawEditor() {
  const route = routeIn(current.network), line = lineOf(editing);
  byId("route-badge").replaceChildren(badge(route));
  setUnlessTyping("route-name", route.name);
  setUnlessTyping("first", clock(route.first));
  setUnlessTyping("last", clock(route.last));
  setUnlessTyping("every", route.every);
  byId("route-colors").replaceChildren(...COLORS.map((color, i) => {
    const button = smallButton("", () => changeRoute((r) => { r.color = color; }));
    button.style.background = color;
    button.setAttribute("aria-label", `Colour ${i + 1}`);
    button.setAttribute("aria-pressed", color === route.color);
    return button;
  }));
  for (const button of document.querySelectorAll("#route-shape button")) {
    button.setAttribute("aria-pressed", button.value === route.shape);
  }

  byId("edit-hint").textContent = route.stops.length === 0 ? "Click the map to place the first stop."
    : route.stops.length === 1 ? "Click where the next stop should be. The route will follow the roads."
    : insertAfter !== null ? "The next stop you click will go after the highlighted one."
    : "Click to add more stops, or click the route to add one part way. Drag the route to send it another way.";
  byId("stop-list").replaceChildren(...route.stops.map((id, i) => {
    const item = document.createElement("li");
    const others = current.network.routes.filter((other) => other.id !== editing && other.stops.includes(id));
    const name = smallButton(stopIn(current.network, id).name, () => {
      insertAfter = insertAfter === i || i === route.stops.length - 1 ? null : i;
      draw();
    });
    name.title = "Add the next stop after this one";
    name.setAttribute("aria-pressed", insertAfter === i);
    const remove = smallButton("×", () => {
      insertAfter = null;
      changeRoute((r) => { r.stops = withoutRepeats(r.stops.filter((_, position) => position !== i)); });
    });
    remove.className = "remove";
    remove.setAttribute("aria-label", `Remove ${name.textContent}`);
    item.append(name, ...others.map(badge), remove);
    return item;
  }));
  byId("route-facts").replaceChildren(...(route.stops.length < 2 ? [] : facts(route, line)).map(([label, value]) => {
    const row = document.createElement("li");
    row.append(textSpan(label), textSpan(value));
    return row;
  }));
}

function facts(route, line) {
  const minutes = (value) => `${Math.round(value)} min`;
  const journeys = route.shape === "loop"
    ? [["Once round", `${km(line.metres_out)}, ${minutes(line.minutes_out)}`]]
    : [["There", `${km(line.metres_out)}, ${minutes(line.minutes_out)}`], ["Back", `${km(line.metres_back)}, ${minutes(line.minutes_back)}`]];
  return [...journeys,
    ["Round trip with breaks", minutes(line.round_trip_min)],
    ["Vehicles needed", vehicles(route, line.vehicles)],
    ["Departures a day", String(line.departures)],
    ["Distance driven a day", `${Math.round(line.km_per_day).toLocaleString()} km`],
    ...usage(route)];
}

function usage(route) {
  const use = results.forRoute(route.id);
  if (!use) return [];
  const hour = use.fullest_hour === null ? "" : ` at ${clock(use.fullest_hour * 60)}`;
  return [
    ["Passengers a day", roughly(use.boardings)],
    ["Fullest", `${use.fullest} of ${use.capacity} people${hour}`],
    ["Running cost a day", results.euros(use.cost)],
    ...(use.cost_each === null ? [] : [["Cost for each passenger", results.euros(use.cost_each, 2)]])];
}

// Leave a box alone while somebody is typing in it.
function setUnlessTyping(id, value) {
  if (document.activeElement !== byId(id)) byId(id).value = value;
}

const withoutRepeats = (stops) => stops.filter((id, i) => id !== stops[i - 1]);
const clock = (minutes) => `${String(Math.floor(minutes / 60) % 24).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
const minutesOf = (text) => {
  const [hours, minutes] = text.split(":").map(Number);
  return hours * 60 + minutes;
};

byId("route-name").addEventListener("change", ({ target }) => {
  const name = target.value.trim();
  if (name) changeRoute((route) => { route.name = name; });
  else target.value = routeIn(current.network).name;
});
for (const button of document.querySelectorAll("#route-shape button")) {
  button.addEventListener("click", () => changeRoute((route) => { route.shape = button.value; }));
}
for (const id of ["first", "last"]) {
  byId(id).addEventListener("change", () => {
    if (!byId("first").value || !byId("last").value) return;
    changeRoute((route) => {
      route.first = minutesOf(byId("first").value);
      route.last = minutesOf(byId("last").value);
      if (route.last < route.first) route.last += 24 * 60;      // the last one leaves after midnight
    });
  });
}
byId("every").addEventListener("change", ({ target }) => {
  const every = Math.min(240, Math.max(1, Math.round(Number(target.value)) || 15));
  target.value = every;
  changeRoute((route) => { route.every = every; });
});

// ---------------------------------------------------------------- one stop

function drawStop() {
  const stop = selectedStop && !editing ? stopIn(current.network, selectedStop) : null;
  byId("stop-details").hidden = !stop;
  if (!stop) return;
  setUnlessTyping("stop-name", stop.name);
  byId("stop-routes").replaceChildren(...current.network.routes.filter((route) => route.stops.includes(stop.id)).map(badge));
}

byId("stop-name").addEventListener("change", ({ target }) => {
  const name = target.value.trim(), id = selectedStop;
  if (name) run(() => change((network) => { stopIn(network, id).name = name; }));
});
byId("close-stop").addEventListener("click", () => {
  selectedStop = null;
  draw();
});

// ---------------------------------------------------------------- the map

drawing.onNetworkPointer({
  click(what, point) {
    if (!current) return;
    if (!editing) {
      if (what?.layer === "routes") return edit(what.route);
      selectedStop = what?.layer === "network-stops" ? what.id : null;
      return draw();
    }
    if (what?.layer === "detours") {
      return changeRoute((route) => { route.detours[what.detour].points.splice(what.number, 1); });
    }
    run(() => addStop(what, point));
  },
  drop(what, point) {
    if (!current) return;
    if (what.layer === "network-stops") run(() => dropStop(what.id, point));
    if (what.layer === "route-legs") changeRoute((route) => bend(route, what, point));
    if (what.layer === "detours") {
      changeRoute((route) => { route.detours[what.detour].points[what.number] = [point.lat, point.lon]; });
    }
  },
});

async function addStop(what, point) {
  const { stops } = routeIn(current.network);
  // Clicking a stop uses that stop. Anywhere else, the server finds one close by or makes a new one.
  const stop = what?.layer === "network-stops" ? stopIn(current.network, what.id) : await api.findStop(locationId, networkId, point);
  if (stop.id === stops[0] && stops.length > 2 && insertAfter === null) {
    return change((network) => { routeIn(network).shape = "loop"; });       // back to the start
  }
  if (stops.includes(stop.id)) {
    return showStatus(`This route already calls at ${stop.name}.`);
  }
  // Clicking part way along the route adds the stop there.
  const position = what?.layer === "route-legs" ? what.leg : insertAfter;
  await change((network) => {
    if (!stopIn(network, stop.id)) network.stops.push(stop);
    routeIn(network).stops.splice(position === null ? stops.length : position + 1, 0, stop.id);
  });
  if (insertAfter !== null) {
    insertAfter = insertAfter + 1 < routeIn(current.network).stops.length - 1 ? insertAfter + 1 : null;
    draw();
  }
}

async function dropStop(id, point) {
  const before = structuredClone(current.network);
  current = await api.moveStop(locationId, networkId, id, point);
  history.push(before);
  const joined = !stopIn(current.network, id);
  if (joined && selectedStop === id) selectedStop = null;
  showStatus(joined ? "The two stops are now one, shared by all their routes." : "");
  draw();
  results.refresh(networkId);
}

// Make one leg of the route pass through a point.
function bend(route, { start, end }, point) {
  let detour = route.detours.find((d) => d.start === start && d.end === end);
  if (!detour) {
    detour = { start, end, points: [] };
    route.detours.push(detour);
  }
  // Keep several points in order, by how far they are from the stop the leg starts at.
  const from = stopIn(current.network, start);
  const squeeze = Math.cos(from.lat * Math.PI / 180);
  const away = ([lat, lon]) => Math.hypot(lat - from.lat, (lon - from.lon) * squeeze);
  detour.points.push([point.lat, point.lon]);
  detour.points.sort((a, b) => away(a) - away(b));
}
