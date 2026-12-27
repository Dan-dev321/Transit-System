// The live world: its clock, and where everything is at each moment.
//
// The server works out what happens, a few seconds ahead of what is on the screen, and sends
// it as a "film" (transit/world.py). This plays the film back, asking for more as it goes.
// Because it is only ever a little ahead, a change to the network shows up almost at once.

import * as api from "./api.js";
import { onPlanChange, plan } from "./plan.js";
import { symbol } from "./symbols.js";
import { balance, byId, clock as asClock, showStatus } from "./ui.js";
import { visuals } from "./visuals.js";

const DAY = 24 * 60 * 60;
const METRES_PER_DEGREE = 111195;   // of latitude
const SECONDS_AHEAD = 3;            // how much film to keep ready, in real seconds
const LEFT_BEHIND_SHOWN = 20 * 60;  // how long a stop is marked after people couldn't get on

let worldOf = null;         // the plan this world belongs to, or null while there isn't one
let time = 0;               // what the clock on the screen says, in seconds since the start of day 1
let filmedUntil = 0;
let fetching = false;
let playing = !matchMedia("(prefers-reduced-motion: reduce)").matches;
let speed = 15;             // seconds of the world for each real second

let shapes = [];            // the stretches of road, each { points, along }
let events = [];            // things still to happen on the screen, in order: { at, happen }
const vehicles = new Map(); // id -> its hops, each from one stop to the next
const cameFrom = new Map(); // id -> the shape of the hop before, for trains longer than a station
const queues = new Map();   // stop id -> Map of the routes wanted ("r1" or "r1,r2") -> people
const rests = new Map();    // vehicle id -> { until, on }: when it leaves again, and who is still on board
const leftBehind = new Map();   // stop id -> when somebody last couldn't get on
let today = null, days = [], reports = [], week = [];

const painters = [], listeners = [];
export const onPaint = (action) => painters.push(action);       // called many times a second
export const onTick = (action) => listeners.push(action);       // called a few times a second, for words

export const getToday = () => today;
export const getDays = () => days;
export const getReports = () => reports;     // on each event, see EventReport in transit/world.py
export const getWeek = () => week;
export const now = () => time;
export const waitingFor = (stop) => [...queues.get(stop) ?? []];     // [routes wanted, people] pairs
export const waitingAt = (stop) => waitingFor(stop).reduce((sum, [, people]) => sum + people, 0);
export const isMarked = (stop) => time - (leftBehind.get(stop) ?? -Infinity) < LEFT_BEHIND_SHOWN;

// ---------------------------------------------------------------- starting and stopping

onPlanChange(() => {
  const wanted = plan.answer ? `${plan.locationId}/${plan.id}` : null;
  if (wanted === worldOf) return;           // the server notices edits by itself
  clear();
  worldOf = wanted;
  if (wanted) receive(() => api.getWorld(plan.locationId, plan.id), startFrom);
});

function clear() {
  shapes = [];
  events = [];
  today = null;
  days = reports = week = [];
  for (const map of [vehicles, cameFrom, queues, rests, leftBehind]) map.clear();
  filmedUntil = time = 0;
  fetching = false;
}

// Ask the server for something, and ignore the answer if another plan was opened meanwhile.
async function receive(request, use) {
  const wanted = worldOf;
  fetching = true;
  try {
    const answer = await request();
    if (wanted === worldOf) use(answer);
  } catch (error) {
    if (wanted !== worldOf) return;
    playing = false;
    showStatus(error.message, "warning");
  } finally {
    if (wanted === worldOf) fetching = false;
  }
  tick();
}

// Show the world exactly as the server describes it.
function startFrom(answer) {
  clear();
  time = filmedUntil = answer.clock;
  addFilm(answer);
  play(time);
}

// While paused, nothing new arrives by itself, so ask for the latest after a change.
export function refresh() {
  if (worldOf && !playing && !fetching) receive(() => api.getWorld(plan.locationId, plan.id), startFrom);
}

export const startAgain = () => receive(() => api.restartWorld(plan.locationId, plan.id), startFrom);

async function skip(seconds) {
  const wanted = worldOf;
  while (wanted && wanted === worldOf && fetching) await soon();
  if (wanted && wanted === worldOf) receive(() => api.advanceWorld(plan.locationId, plan.id, { seconds, skip: true }), startFrom);
}

const soon = () => new Promise((resolve) => { setTimeout(resolve, 50); });

// Move the clock on to a later time, a day at a time at most.
export async function skipTo(target) {
  const wanted = worldOf;
  showStatus("Moving the clock on…");
  while (wanted === worldOf && target - filmedUntil > 1) {
    if (fetching) await soon();
    else {
      const before = filmedUntil;
      await receive(() => api.advanceWorld(plan.locationId, plan.id, { seconds: Math.min(DAY, target - filmedUntil), skip: true }), startFrom);
      if (filmedUntil <= before) return;        // it didn't work, and the reason is on the screen
    }
  }
  showStatus("");
}

// ---------------------------------------------------------------- the film

function addFilm(film) {
  film.shapes.forEach((points, i) => { shapes[film.first_shape + i] = measure(points); });
  for (const hop of film.hops) {
    if (!vehicles.has(hop.vehicle)) vehicles.set(hop.vehicle, []);
    vehicles.get(hop.vehicle).push(hop);
  }
  const added = [
    ...film.queues.map(([at, stop, wants, people]) => ({ at, happen: () => setWaiting(stop, wants, people) })),
    ...film.rests.map(([at, vehicle, until, on]) => ({ at, happen: () => rests.set(vehicle, { until, on }) })),
    ...film.turned_away.map(([at, stop]) => ({ at, happen: () => leftBehind.set(stop, at) })),
    ...film.gone.map(([at, vehicle]) => ({ at, happen: () => { vehicles.delete(vehicle); cameFrom.delete(vehicle); rests.delete(vehicle); } })),
    { at: film.clock, happen: () => { ({ today, days, reports, week } = film); } },
  ];
  events = [...events, ...added.sort((a, b) => a.at - b.at)];
  filmedUntil = film.clock;
}

function setWaiting(stop, wants, people) {
  if (!queues.has(stop)) queues.set(stop, new Map());
  if (people) queues.get(stop).set(wants, people);
  else queues.get(stop).delete(wants);
}

function play(until) {
  time = until;
  let done = 0;
  while (done < events.length && events[done].at <= time) events[done++].happen();
  if (done) events = events.slice(done);
  // Forget hops that are over, but keep the last one: the vehicle is still at the end of it.
  for (const [id, hops] of vehicles) {
    while (hops.length > 1 && hops[1].leaves <= time) cameFrom.set(id, hops.shift().shape);
  }
}

let lastFrame = 0;
let needsPaint = true;          // while paused, only paint when something has moved
export const paintSoon = () => { needsPaint = true; };

function frame(now) {
  requestAnimationFrame(frame);
  if (now - lastFrame < 1000 / visuals.frames - 4) return;     // a little early is better than a frame late
  const passed = Math.min((now - lastFrame) / 1000, 0.25);     // after a pause, carry on from where it was
  lastFrame = now;
  if (worldOf && playing) {
    play(Math.min(time + passed * speed, filmedUntil));
    if (!fetching && filmedUntil - time < SECONDS_AHEAD * speed / 2) {
      receive(() => api.advanceWorld(plan.locationId, plan.id,
        { seconds: Math.max(4, SECONDS_AHEAD * speed), shapes_known: shapes.length }), addFilm);
    }
  }
  if (!(worldOf && playing) && !needsPaint) return;
  needsPaint = false;
  for (const paint of painters) paint();
}

// ---------------------------------------------------------------- where things are

// How far along the line each point is, as a share of the whole.
function measure(points) {
  const squeeze = Math.cos(points[0][0] * Math.PI / 180);
  const along = [0];
  for (let i = 1; i < points.length; i += 1) {
    along.push(along[i - 1] + Math.hypot(points[i][0] - points[i - 1][0], (points[i][1] - points[i - 1][1]) * squeeze));
  }
  const total = along.at(-1) || 1;
  return { points, along: along.map((distance) => distance / total), metres: total * METRES_PER_DEGREE };
}

// Where a vehicle is now and what it is doing, or null if it hasn't set off yet.
export function whereIs(id) {
  const hop = vehicles.get(id)?.[0];
  if (!hop || hop.leaves > time) return null;
  const share = Math.min(1, (time - hop.leaves) / Math.max(1, hop.arrives - hop.leaves));
  const { lat, lon, from, to } = pointAlong(shapes[hop.shape], share);
  const isStopped = share === 1, rest = isStopped && rests.get(id)?.until > time ? rests.get(id) : null;
  return { id, hop, isStopped, on: rest ? rest.on : isStopped ? hop.staying_on : hop.on_board, restsUntil: rest?.until ?? null, share, from, to, lat, lon };
}

// The point a share of the way along a shape, and the two corners it is between. Less than 0 or
// more than 1 carries straight on past the end.
function pointAlong({ points, along }, share) {
  let i = along.findIndex((distance) => distance >= share);
  if (i < 0) i = along.length - 1;
  if (i < 1) i = 1;
  const a = points[i - 1], b = points[i] ?? a;
  const part = (share - along[i - 1]) / ((along[i] - along[i - 1]) || 1);
  return { from: a, to: b, lat: a[0] + (b[0] - a[0]) * part, lon: a[1] + (b[1] - a[1]) * part };
}

// Where each carriage of a train is, from the front, with the middle of the train at its place.
export function carriages({ id, hop, share }, count, spacing) {
  const shape = shapes[hop.shape], before = shapes[cameFrom.get(id)], half = count * spacing / 2;
  // The back of it may still be on the track before, unless it turned round at this station.
  const carriesOn = before && sameWay(before, shape);
  let middle = share * shape.metres;
  if (shape.metres > 2 * half) {            // at the ends of the line, keep all of it on the track
    if (!carriesOn) middle = Math.max(middle, half);
    if (hop.to_end) middle = Math.min(middle, shape.metres - half);
  }
  return Array.from({ length: count }, (_, car) => {
    const metres = middle + ((count - 1) / 2 - car) * spacing;
    if (metres < 0 && carriesOn) return pointAlong(before, 1 + metres / before.metres);
    return pointAlong(shape, metres / shape.metres);
  });
}

function sameWay(before, after) {
  const [a, b] = before.points.slice(-2), [c, d] = after.points;
  const squeeze = Math.cos(b[0] * Math.PI / 180) ** 2;
  const joins = Math.abs(b[0] - c[0]) + Math.abs(b[1] - c[1]) < 1e-4;
  return joins && (b[0] - a[0]) * (d[0] - c[0]) + (b[1] - a[1]) * (d[1] - c[1]) * squeeze > 0;
}

export const allVehicles = () => [...vehicles.keys()].map(whereIs).filter(Boolean);

// ---------------------------------------------------------------- the controls

export const timeOfDay = (when = time) => asClock(Math.floor(when % DAY / 60));

function tick() {
  byId("day").textContent = worldOf && today ? `Day ${Math.floor(time / DAY) + 1} ${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][Math.floor(time / DAY) % 7]}` : "Starting…";
  byId("time").textContent = worldOf && today ? timeOfDay() : "";
  drawMoney();
  if (byId("play").dataset.playing !== String(playing)) {         // don't replace it mid-click
    byId("play").dataset.playing = playing;
    byId("play").setAttribute("aria-label", playing ? "Pause" : "Play");
    byId("play").replaceChildren(symbol(playing ? "pause" : "play"));
  }
  for (const listener of listeners) listener();
  needsPaint = true;
}

// Today's fares minus today's costs.
function drawMoney() {
  const money = byId("money");
  money.hidden = !(worldOf && today);
  if (money.hidden) return;
  const profit = today.income - today.cost;
  money.replaceChildren(Object.assign(document.createElement("strong"), { textContent: balance(profit), className: profit < 0 ? "loss" : "" }), " today");
  money.title = `€${today.income.toLocaleString()} in fares, minus €${today.cost.toLocaleString()} in costs`;
}

function togglePlaying() {
  playing = !playing;
  tick();
}

byId("play").addEventListener("click", togglePlaying);
byId("skip").addEventListener("click", () => skip(60 * 60));
byId("speed").value = speed;
byId("speed").addEventListener("change", ({ target }) => {
  speed = Number(target.value);
  playing = true;
  tick();
});
document.addEventListener("keydown", (event) => {
  if (event.key !== " " || event.target.closest?.("input, select, button, summary")) return;
  event.preventDefault();
  togglePlaying();
});

setInterval(tick, 250);
requestAnimationFrame(frame);
