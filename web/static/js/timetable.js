// The timetable card in Edit mode: a number of buses for each part of the day.
//
// Each period is set either by how many buses it uses or by how often they run. The server
// works out the other one (transit/lines.py).

import { lineOf } from "./plan.js";
import { clock, count, inputBox, minutesOf, smallButton } from "./ui.js";

const DAY = 24 * 60;

// The contents of the card. `change(edit)` changes a copy of the route and saves it.
export function timetable(route, change) {
  const line = lineOf(route.id);
  if (!route.periods.length) {
    return [
      firstAndLast(route, change),
      note(`Every ${route.every} minutes${line.vehicles ? `, using ${count(line.vehicles, "vehicle")}` : ""}.`),
      smallButton("Change it through the day", () => change((copy) => {
        copy.periods = [{ start: route.first, end: route.last, buses: line.vehicles || 1, every: null }];
      })),
    ];
  }
  const table = document.createElement("table");
  table.className = "periods";
  const head = table.createTHead().insertRow();
  for (const text of ["From", "To", "Buses", "Every", ""]) head.append(Object.assign(document.createElement("th"), { textContent: text }));
  const body = table.createTBody();
  route.periods.forEach((period, i) => body.append(row(period, line.spells[i], i, change)));
  return [
    note("Set how many buses run, or how many minutes apart. The other is worked out for you."),
    picture(route, line), table,
    buttons(route, change),
    note(`${count(line.departures, "departure")} a day. A round trip takes ${Math.round(line.round_trip_min)} minutes with breaks.`),
  ];
}

function firstAndLast(route, change) {
  const row = document.createElement("div");
  row.className = "row";
  for (const [name, text] of [["first", "First departure"], ["last", "Last departure"]]) {
    const input = inputBox({ id: name, type: "time", value: clock(route[name]) }, (typed, target) => {
      if (!typed) target.value = target.dataset.saved;
      else change((copy) => {
        copy[name] = minutesOf(typed);
        copy.last = copy.last % DAY + (copy.last % DAY < copy.first ? DAY : 0);       // it may leave after midnight
      });
    });
    const box = document.createElement("div");
    box.append(Object.assign(document.createElement("label"), { htmlFor: name, textContent: text }), input);
    row.append(box);
  }
  return row;
}

const note = (text) => Object.assign(document.createElement("p"), { className: "hint", textContent: text });

function row(period, spell, i, change) {
  const element = document.createElement("tr");
  const box = (name, options, isWorkedOut, save) => {
    const input = inputBox({ id: `period-${i}-${name}`, ...options }, (text, target) => {
      if (text === "") target.value = target.dataset.saved;
      else save(text);
    });
    input.setAttribute("aria-label", `${{ start: "From", end: "To", buses: "Buses", every: "Minutes between buses" }[name]}, period ${i + 1}`);
    input.classList.toggle("worked-out", isWorkedOut);
    element.insertCell().append(input);
  };
  box("start", { type: "time", value: clock(period.start) }, false, (text) => change((route) => moveStart(route.periods, i, minutesOf(text))));
  box("end", { type: "time", value: clock(period.end) }, false, (text) => change((route) => moveEnd(route.periods, i, minutesOf(text))));
  const whole = (text) => Math.min(240, Math.max(1, Math.round(Number(text)) || 1));
  const number = { type: "number", min: 1, max: 240 };
  box("buses", { ...number, value: period.buses ?? spell?.vehicles ?? "" }, period.buses === null,
    (text) => change((route) => Object.assign(route.periods[i], { buses: whole(text), every: null })));
  box("every", { ...number, value: period.every ?? spell?.every ?? "" }, period.every === null,
    (text) => change((route) => Object.assign(route.periods[i], { every: whole(text), buses: null })));
  const remove = smallButton("×", () => change((route) => { route.periods.splice(i, 1); }));
  remove.className = "remove";
  remove.setAttribute("aria-label", `Remove period ${i + 1}`);
  element.insertCell().append(remove);
  return element;
}

// Periods that touch keep touching when the time between them is moved.
function moveStart(periods, i, start) {
  const before = periods[i - 1];
  if (before && (before.end === periods[i].start || before.end > start) && start > before.start) before.end = start;
  periods[i].start = start;
  if (periods[i].end <= start) periods[i].end += DAY;
}

function moveEnd(periods, i, end) {
  const after = periods[i + 1];
  const wanted = end <= periods[i].start ? end + DAY : end;           // the next morning
  if (after && (after.start === periods[i].end || after.start < wanted) && wanted < after.end) after.start = wanted;
  periods[i].end = wanted;
}

function buttons(route, change) {
  const row = document.createElement("div");
  row.className = "row";
  row.append(smallButton("Add a period", () => change((copy) => {
    const last = copy.periods.at(-1);
    if (last.end < DAY - 60) {
      copy.periods.push({ start: last.end, end: Math.max(last.end + 60, route.last), buses: last.buses, every: last.every });
    } else {                            // no room after it, so split it in two
      const middle = Math.round((last.start + Math.min(last.end, DAY)) / 120) * 60;
      copy.periods.push({ ...last, start: middle });
      last.end = middle;
    }
  })), smallButton("Same all day", () => change((copy) => { copy.periods = []; })));
  return row;
}

// The day from left to right, with taller blocks where more buses run.
function picture(route, line) {
  const strip = document.createElement("div");
  strip.className = "day-strip";
  strip.setAttribute("aria-hidden", "true");
  const most = Math.max(1, ...line.spells.map(({ vehicles }) => vehicles));
  const length = Math.max(DAY, line.spells.at(-1)?.end ?? 0);
  for (const { start: from, end, vehicles } of line.spells) {
    const block = document.createElement("i");
    block.style.cssText = `left: ${100 * from / length}%; width: ${100 * (end - from) / length}%; height: ${100 * vehicles / most}%; background: ${route.color}`;
    block.textContent = vehicles;
    strip.append(block);
  }
  return strip;
}
