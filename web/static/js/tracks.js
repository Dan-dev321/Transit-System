// Laying tracks, in Edit mode: double-click for a station, click one station after another to
// join them, and drag a track to send it another way.

import * as api from "./api.js";
import { hideCard, showCard } from "./card.js";
import { change, moveStop, network, plan, routesAt, run, stopCalled } from "./plan.js";
import { badge, binButton, byId, count, figures, inputBox, km, millions, showStatus, smallButton } from "./ui.js";

let laying = false;
let station = null;         // id of the station that the next track starts from
let track = null;           // id of the chosen track
let newKind = "street";     // what the next track will be
let redrawMap = () => {};

export const isLaying = () => laying;
export const chosen = () => ({ station, track });
export const onChange = (action) => { redrawMap = action; };

export function start() {
  laying = true;
  choose({});
}

export function stop() {
  laying = false;
  station = track = null;
}

function choose({ station: a = null, track: b = null }) {
  station = a;
  track = b;
  draw();
  redrawMap();
}

const trackCalled = (id, within = network()) => within.tracks.find((other) => other.id === id);
const drawnTrack = (id) => plan.answer.tracks.find((other) => other.id === id);
const newId = () => `t${Math.max(0, ...network().tracks.map(({ id }) => Number(id.slice(1)) || 0)) + 1}`;

// Changes wait their turn to be saved, and what one is about may have been deleted by the time
// it comes. Then there is nothing to do.
const changeTrack = (id, action) => run(() => trackCalled(id) && change((copy) => action(trackCalled(id, copy), copy)));
const changeStation = (id, action) => run(() => stopCalled(id) && change((copy) => action(stopCalled(id, copy), copy)));

// ---------------------------------------------------------------- the bar and the card

export function draw() {
  if (!laying) return;
  if (station && !stopCalled(station)?.station) station = null;
  if (track && !trackCalled(track)) track = null;
  const { building_cost: cost, tracks } = plan.answer, blocked = tracks.filter(({ problem }) => problem).length;
  const stations = network().stops.filter((stop) => stop.station).length;
  byId("track-hint").textContent = blocked ? `${count(blocked, "track")} in red can't be used yet. Click one to see why.`
    : !stations ? "Double-click the map to add a station."
    : station ? `Click another station to lay track from ${stopCalled(station).name}, or double-click for a new one.`
    : !tracks.length ? "Click one station, then another, to lay track between them."
    : "Click a station to carry on from it. Drag a track to send it another way, as many times as you like.";
  byId("track-cost").textContent = cost.total ? `${millions(cost.total)} to build` : "";
  for (const button of document.querySelectorAll("#track-depth button")) {
    button.setAttribute("aria-pressed", button.value === newKind);
  }
  if (track) drawTrack();
  else if (station) drawStation();
  else hideCard();
}

function drawStation() {
  const stop = stopCalled(station), lines = routesAt(station);
  const name = inputBox({ id: "stop-name", maxLength: 60, value: stop.name }, (text, input) => {
    const wanted = text.trim() || stop.name;
    input.value = wanted;
    changeStation(stop.id, (copy) => { copy.name = wanted; });
  });
  name.setAttribute("aria-label", "Name of the station");
  const list = document.createElement("div");
  list.className = "badges";
  list.append(...lines.map((route) => badge(route)));
  const used = lines.length > 0;
  const remove = binButton("Delete this station and the tracks that reach it", () => changeStation(stop.id, (_, copy) => {
    copy.tracks = copy.tracks.filter(({ start, end }) => start !== stop.id && end !== stop.id);
    copy.stops = copy.stops.filter(({ id }) => id !== stop.id);
  }), "Delete station");
  showCard("Station", [name, list, note("Drag it to move it. Its tracks follow."),
    used ? note("To delete it, first take it off its routes.") : remove], () => choose({}));
}

function drawTrack() {
  const chosenTrack = trackCalled(track), drawn = drawnTrack(track);
  const { start, end, kind, points } = chosenTrack;
  const edit = (action) => changeTrack(chosenTrack.id, action);
  const kinds = document.createElement("div");
  kinds.className = "switch";
  for (const [value, { label }] of Object.entries(KINDS)) {
    const button = smallButton(label, () => edit((copy) => { copy.kind = value; }));
    button.setAttribute("aria-pressed", kind === value);
    kinds.append(button);
  }
  const buttons = document.createElement("div");
  buttons.className = "row";
  if (points.length) buttons.append(smallButton(kind === "street" ? "Shortest way" : "Straighten", () => edit((copy) => { copy.points = []; })));
  buttons.append(binButton("Delete this track", () => edit((_, copy) => { copy.tracks = copy.tracks.filter(({ id }) => id !== chosenTrack.id); }), "Delete track"));
  showCard("Track", [
    figures([["Between", stopCalled(start).name], ["and", stopCalled(end).name], ["Length", km(drawn.metres)]]), kinds,
    ...(drawn.problem ? [Object.assign(document.createElement("p"), { className: "warning", textContent: `${drawn.problem} ${KINDS[kind].mend}` })] : []),
    note(KINDS[kind].about), note(`${KINDS[kind].drag}${points.length ? " Click a dot to take it out." : ""}`),
    buttons], () => choose({}));
}

// What to say about each kind of track. What can use them is decided in transit/modes.py.
const KINDS = {
  street: { label: "Street", about: "Follows the roads. Trams, overground and underground trains can use it.",
    drag: "Drag a dot to send it along other streets.", mend: "Drag it along other streets, or move the station." },
  open: { label: "Open", about: "Goes over fields, and anywhere without a building. Trains can use it, but not trams.",
    drag: "Drag a dot to curve it, as many times as you like.", mend: "Curve it around them, or use a street or a tunnel." },
  tunnel: { label: "Tunnel", about: "Goes under anything. Only underground trains can use it.",
    drag: "Drag a dot to curve it, as many times as you like.", mend: "" },
};

const note = (text) => Object.assign(document.createElement("p"), { className: "hint", textContent: text });

for (const button of document.querySelectorAll("#track-depth button")) {
  button.addEventListener("click", () => {
    newKind = button.value;
    draw();
  });
}

// ---------------------------------------------------------------- the map

export function click(what) {
  if (what?.layer === "track-points") {
    return changeTrack(what.track, ({ points }) => points.splice(what.number, 1));
  }
  if (what?.layer === "track-grab" || what?.layer === "track-middles") return choose({ track: what.track });
  if (what?.layer !== "network-stops") return choose({});
  if (!stopCalled(what.id).station) return showStatus("That is only a bus stop. Double-click it to make it a station too.");
  if (!station || station === what.id) return choose({ station: station === what.id ? null : what.id });
  lay(station, what.id);
}

// Join two stations, unless they are already joined, and carry on from the second.
function lay(from, to) {
  const isThere = network().tracks.some(({ start, end }) => (start === from && end === to) || (start === to && end === from));
  choose({ station: to });
  if (isThere) return;
  run(() => {
    // Either could have been deleted, or joined to another, by a change that was still being saved.
    if (stopCalled(from)?.station && stopCalled(to)?.station) return change((copy) => copy.tracks.push({ id: newId(), start: from, end: to, points: [], kind: newKind }));
  });
}

let addingSince = 0;            // the clicks of a double-click on a new station also reach click()
export function doubleClick(point) {
  if (Date.now() - addingSince < 400) return;
  addingSince = Date.now();
  run(async () => {
    const stop = await api.findStop(plan.locationId, plan.id, { ...point, station: newKind });
    if (!stopCalled(stop.id)?.station) {
      await change((copy) => {
        const old = stopCalled(stop.id, copy);
        if (old) old.station = true;            // a bus stop that is now a station as well
        else copy.stops.push(stop);
      });
    }
    choose({ station: stop.id });
  });
}

export function drop(what, point) {
  if (what.layer === "network-stops") return run(() => stopCalled(what.id) && moveStop(what.id, point));
  const place = [point.lat, point.lon];
  changeTrack(what.track, ({ points }) => {
    if (what.layer === "track-points") points[what.number] = place;
    else points.splice(what.number ?? nearestMiddle(what.track, point), 0, place);
  });
}

// Dragging a track anywhere along it adds a point to the section that was dragged.
function nearestMiddle(id, { lat, lon }) {
  const squeeze = Math.cos(lat * Math.PI / 180);
  const away = drawnTrack(id).middles.map((middle) => Math.hypot(middle[0] - lat, (middle[1] - lon) * squeeze));
  return away.indexOf(Math.min(...away));
}
