// The network that is open, and every change to it.
//
// Each change follows the same steps: copy the network, change the copy, and send it to
// the server, which finds the way along the roads and sends everything back. Then every
// part of the page that shows the network draws itself again.

import * as api from "./api.js";
import { showStatus } from "./ui.js";

// `answer` is the last one from the server: { network, lines, tracks, building_cost, real_stops, modes }.
export const plan = { locationId: null, id: null, answer: null, all: [], canUndo: false };

let history = [];           // earlier versions of the network, for Undo
const listeners = [];

// Call action({ edited }) after the network changes. `edited` is false if it was only opened.
export const onPlanChange = (action) => listeners.push(action);

function announce(edited) {
  plan.canUndo = history.length > 0;
  for (const listener of listeners) listener({ edited });
}

// ---------------------------------------------------------------- looking things up

export const network = () => plan.answer.network;
export const routeCalled = (id, within = network()) => within.routes.find((route) => route.id === id);
export const stopCalled = (id, within = network()) => within.stops.find((stop) => stop.id === id);
export const vehicleCalled = (id, within = network()) => within.garage.find((vehicle) => vehicle.id === id);
export const modeOf = ({ mode }) => plan.answer.modes.find(({ id }) => id === mode);
// Trams and trains need tracks. Everything on one route runs on the same thing.
export const usesTracks = (route) => modeOf(vehicleCalled(route.shifts[0].vehicle)).runs_on === "tracks";
export const vehiclesFor = (route) => network().garage.filter((vehicle) => (modeOf(vehicle).runs_on === "tracks") === usesTracks(route));
export const lineOf = (id) => plan.answer.lines.find(({ route }) => route === id);
export const routesAt = (stopId) => network().routes.filter((route) => route.stops.includes(stopId));

// ---------------------------------------------------------------- one change at a time

let queue = Promise.resolve();
let visit = 0;              // goes up each time a location is opened

// Run changes in order, so that quick clicks can't overtake each other. A change that
// goes wrong must never stop the ones after it, so every error is dealt with here.
export function run(task) {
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
    await load(plan.id);
  } catch {
    plan.id = null;
    await openFirst().catch((error) => console.error(error));
  }
}

// Ask the server for a network. Its answer is ignored if another location was opened meanwhile.
async function load(id) {
  const wanted = visit;
  const [answer, all] = await Promise.all([api.getNetwork(plan.locationId, id), api.getNetworks(plan.locationId)]);
  if (wanted !== visit) return;
  Object.assign(plan, { id, answer, all });
  announce(false);
}

// Send a new version to the server. `request` returns its answer.
async function save(request) {
  const wanted = visit, before = structuredClone(network());
  const answer = await request();
  if (wanted !== visit) return;
  plan.answer = answer;
  history.push(before);
  showStatus("");
  announce(true);
}

// Change a copy of the network and save it. Only call this inside run().
export function change(edit) {
  const copy = structuredClone(network());
  edit(copy);
  return save(() => api.saveNetwork(plan.locationId, plan.id, copy));
}

export const moveStop = (stopId, point) => save(() => api.moveStop(plan.locationId, plan.id, stopId, point));

export function undo() {
  run(async () => {
    if (!history.length) return;
    const wanted = visit;
    const answer = await api.saveNetwork(plan.locationId, plan.id, history.at(-1));
    if (wanted !== visit) return;
    plan.answer = answer;
    history.pop();
    showStatus("");
    announce(true);
  });
}

// Work everything out again, after a setting that affects every plan was changed.
export const reload = () => load(plan.id);

// ---------------------------------------------------------------- opening

// Open a location's plan: the one that was open before, or else the first.
export function setLocation(id) {
  if (id !== plan.locationId) plan.id = null;
  close();
  plan.locationId = id;
  return id ? run(openFirst) : undefined;
}

function close() {
  visit += 1;
  history = [];
  Object.assign(plan, { answer: null, all: [] });
  announce(false);
}

async function openFirst() {
  const wanted = visit, { locationId } = plan;
  let all = await api.getNetworks(locationId);
  if (!all.length) {
    await api.addNetwork(locationId, "Plan A");
    all = await api.getNetworks(locationId);
  }
  if (wanted !== visit) return;
  await open(all.some(({ id }) => id === plan.id) ? plan.id : all[0].id);
}

export async function open(id) {
  history = [];
  await load(id);
}

export async function deleteOpenPlan() {
  await api.deleteNetwork(plan.locationId, plan.id);
  plan.id = null;
  await openFirst();
}
