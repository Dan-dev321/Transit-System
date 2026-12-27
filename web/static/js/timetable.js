// The Buses and times card in Edit mode: which vehicles a route uses, and when.
//
// A route has a list of shifts. Each is some vehicles of one type, set either by how many there
// are or by how often they run. The server works out the other one (transit/lines.py).

import { lineOf, modeOf, vehicleCalled, vehiclesFor } from "./plan.js";
import { binButton, clock, count, inputBox, minutesOf, smallButton, textSpan } from "./ui.js";

const DAY = 24 * 60;

// The contents of the card. `change(edit)` changes a copy of the route and saves it.
export function timetable(route, change) {
  const line = lineOf(route.id);
  const worked = (i) => line.shifts.find(({ shift }) => shift === i);     // missing until there are two stops
  return [
    note("Set how many run, or how many minutes apart. The other is worked out for you."),
    picture(route, worked),
    ...route.shifts.map((shift, i) => row(route, shift, worked(i), i, change)),
    smallButton(`Add more ${modeOf(vehicleCalled(route.shifts[0].vehicle)).vehicles}`, () => change(addShift)),
    note(line.departures ? `${count(line.departures, "departure")} a day, using up to ${count(line.vehicles, "vehicle")}. ${
      line.kinds.map((kind) => `A round trip by ${vehicleCalled(kind.vehicle).name} takes ${Math.round(kind.round_trip_min)} minutes with breaks.`).join(" ")}` : ""),
  ];
}

const note = (text) => Object.assign(document.createElement("p"), { className: "hint", textContent: text });

// "3 × 55-seat bus"
export const describeShift = ({ vehicle, vehicles }) => `${vehicles} × ${vehicleCalled(vehicle).name}`;

function row(route, shift, worked, i, change) {
  const box = document.createElement("div");
  box.className = "shift";
  const edit = (values) => change((copy) => Object.assign(copy.shifts[i], values));

  const choice = document.createElement("select");
  choice.id = `shift-${i}-vehicle`;
  choice.setAttribute("aria-label", `Vehicle ${i + 1}`);
  choice.append(...vehiclesFor(route).map(({ id, name }) =>
    Object.assign(document.createElement("option"), { value: id, textContent: name, selected: id === shift.vehicle })));
  choice.addEventListener("change", () => edit({ vehicle: choice.value }));
  const top = document.createElement("div");
  top.className = "row";
  top.append(choice, Object.assign(smallButton("Split", () => change((copy) => split(copy.shifts, i))), {
    className: "link", title: "Divide these hours in two, to use a different number in each" }));
  if (route.shifts.length > 1) top.append(binButton(`Remove these ${vehicleCalled(shift.vehicle).name} times`, () => change((copy) => { copy.shifts.splice(i, 1); })));

  const fields = document.createElement("div");
  fields.className = "fields";
  const field = (name, label, options, isWorkedOut, save) => {
    const input = inputBox({ id: `shift-${i}-${name}`, ...options }, (text, target) => {
      if (text === "") target.value = target.dataset.saved;
      else save(text);
    });
    input.classList.toggle("worked-out", isWorkedOut);
    const cell = document.createElement("div");
    cell.append(Object.assign(document.createElement("label"), { htmlFor: input.id, textContent: label }), input);
    fields.append(cell);
  };
  const whole = (text) => Math.min(240, Math.max(1, Math.round(Number(text)) || 1));
  const number = { type: "number", min: 1, max: 240 };
  field("count", "How many", { ...number, value: shift.count ?? worked?.vehicles ?? "" }, shift.count === null, (text) => edit({ count: whole(text), every: null }));
  field("every", "Every (min)", { ...number, value: shift.every ?? worked?.every ?? "" }, shift.every === null, (text) => edit({ every: whole(text), count: null }));
  field("start", "First leaves", { type: "time", value: clock(shift.start) }, false, (text) => change((copy) => moveStart(copy.shifts, i, minutesOf(text))));
  field("end", "Last leaves", { type: "time", value: clock(shift.end) }, false, (text) => change((copy) => moveEnd(copy.shifts, i, minutesOf(text))));
  box.append(top, fields);
  if (worked && worked.first !== shift.start) box.append(note(`The first leaves at ${clock(worked.first)}, to fill the gaps between the others.`));
  return box;
}

// Extra vehicles for the morning rush, of a type the route doesn't use yet if there is one.
function addShift(route) {
  const used = new Set(route.shifts.map(({ vehicle }) => vehicle));
  const small = vehiclesFor(route).filter(({ id }) => !used.has(id)).sort((a, b) => a.seats - b.seats)[0];
  route.shifts.push({ vehicle: small?.id ?? route.shifts[0].vehicle, start: 7 * 60, end: 9 * 60 + 30, count: 2, every: null });
}

function split(shifts, i) {
  const shift = shifts[i], middle = Math.round((shift.start + shift.end) / 60) * 30;
  if (middle <= shift.start || middle >= shift.end) return;
  shifts.splice(i + 1, 0, { ...shift, start: middle });
  shift.end = middle;
}

// Two shifts of the same type that touch keep touching when the time between them is moved.
function moveStart(shifts, i, start) {
  const shift = shifts[i];
  const before = shifts.find((other) => other !== shift && other.vehicle === shift.vehicle && other.end === shift.start);
  if (before && start > before.start) before.end = start;
  shift.start = start;
  if (shift.end < start) shift.end += DAY;
  if (shift.end - start >= DAY) shift.end -= DAY;
}

function moveEnd(shifts, i, end) {
  const shift = shifts[i], wanted = end < shift.start ? end + DAY : end;           // the next morning
  const after = shifts.find((other) => other !== shift && other.vehicle === shift.vehicle && other.start === shift.end);
  if (after && wanted < after.end && wanted < DAY) after.start = wanted;
  shift.end = wanted;
}

// The day from left to right, with a bar for each shift.
function picture(route, worked) {
  const chart = document.createElement("div");
  chart.className = "day-chart";
  chart.setAttribute("aria-hidden", "true");
  const length = Math.max(DAY, ...route.shifts.map(({ end }) => end));
  route.shifts.forEach((shift, i) => {
    const line = document.createElement("div"), bar = document.createElement("i");
    bar.style.cssText = `left: ${100 * shift.start / length}%; width: ${100 * (shift.end - shift.start) / length}%; background: ${route.color}`;
    line.append(bar);
    const text = textSpan(worked(i) ? describeShift(worked(i)) : vehicleCalled(shift.vehicle).name);
    // Beside the bar if there is no room on it.
    const isShort = (shift.end - shift.start) / length < 0.45;
    text.style.cssText = isShort ? `left: calc(${100 * shift.end / length}% + 6px)` : `left: calc(${100 * shift.start / length}% + 8px); color: white`;
    if (isShort && shift.end / length > 0.6) text.style.cssText = `right: calc(${100 - 100 * shift.start / length}% + 6px)`;
    line.append(text);
    chart.append(line);
  });
  return chart;
}
