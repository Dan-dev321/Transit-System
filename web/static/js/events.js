// The Events tab: holidays, matches and anything else that makes a day different.
//
// The calendar belongs to the location (transit/calendar.py). It is shown as a week, lists of
// events and special days, and a report on how each event went. Choosing one opens a form,
// and nothing changes until the form is saved.

import * as api from "./api.js";
import { drawEvents, showPlace } from "./events-map.js";
import * as live from "./live.js";
import { plan, stopCalled } from "./plan.js";
import { isPlanningEvents, onScreenChange } from "./screen.js";
import { binButton, byId, clock, figures, minutesOf, showStatus, smallButton, textSpan } from "./ui.js";

const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const DAY = 24 * 60;
const NEAR_M = 80;              // a click this close to a named place means that place

let examples = { events: [], days: [], purposes: [] };
let location = null, locationId = null;
let calendar = null;
let form = null;                // { type: "event", "day" or "usual", draft, isNew, picking }

export const setExamples = (events, days, purposes) => { examples = { events, days, purposes }; };

export async function setLocation(id, opened) {
  locationId = id;
  location = opened;
  calendar = form = null;
  drawEvents([]);
  if (!id) return;
  try {
    const answer = await api.getCalendar(id);
    if (id !== locationId) return;
    calendar = answer;
    draw();
  } catch (error) {
    showStatus(error.message, "warning");
  }
}

// ---------------------------------------------------------------- saving

// Change a copy of the calendar and save it. The live world notices by itself.
async function change(edit) {
  const id = locationId, copy = structuredClone(calendar);
  edit(copy);
  try {
    const answer = await api.saveCalendar(id, copy);
    if (id !== locationId) return false;
    calendar = answer;
    form = null;
    showStatus("");
    draw();
    live.refresh();
    return true;
  } catch (error) {
    showStatus(error.message, "warning");       // the form stays open, so nothing typed is lost
    return false;
  }
}

const newId = (list, letter) => `${letter}${Math.max(0, ...list.map(({ id }) => Number(id.slice(1)) || 0)) + 1}`;

function put(list, item) {
  const position = list.findIndex(({ id }) => id === item.id);
  if (position < 0) list.push(item);
  else list[position] = item;
}

// ---------------------------------------------------------------- the lists

function draw() {
  if (!calendar) return;
  drawEvents(form?.type === "event" ? [form.draft] : calendar.events);
  if (!isPlanningEvents()) return;
  byId("event-lists").hidden = Boolean(form);
  byId("event-form").hidden = !form;
  if (form) return drawForm();

  byId("event-list").replaceChildren(...calendar.events.map((event) =>
    choice(event.name, `${event.place.name}, ${describe(event.when)} at ${clock(event.start)}`, () => open("event", event))));
  byId("special-list").replaceChildren(...calendar.special.map((day) =>
    choice(day.kind.name, describe(day.when), () => open("day", day))));
  byId("usual-list").replaceChildren(...["weekday", "saturday", "sunday"].map((id) =>
    choice(calendar.usual[id].name, "", () => open("usual", { id, kind: calendar.usual[id] }))));
  byId("event-examples").replaceChildren(...examples.events.map((example) => smallButton(example.name, () => openExample(example))));
  byId("day-examples").replaceChildren(...examples.days.map((kind) =>
    smallButton(kind.name, () => open("day", { id: "", kind, when: { day: nextDay(), lasts: 1, weekdays: [] } }, true))));
  drawLive();
}

const nextDay = () => Math.floor(live.now() / 60 / DAY) + 2;

function describe({ day, lasts, weekdays }) {
  if (day === null) return `every ${weekdays.map((i) => WEEKDAYS[i]).join(", ")}`;
  return lasts > 1 ? `days ${day} to ${day + lasts - 1}` : `day ${day}, ${WEEKDAYS[(day - 1) % 7]}`;
}

function choice(text, detail, action) {
  const item = document.createElement("li");
  const button = smallButton("", action);
  button.append(text, textSpan(detail));
  item.append(button);
  return item;
}

// The week and the reports change as the world runs.
let drawnWeek = "", drawnReports = "";
function drawLive() {
  if (!isPlanningEvents() || form) return;
  const week = live.getWeek(), reports = live.getReports();
  if (drawnWeek !== JSON.stringify(week)) {
    drawnWeek = JSON.stringify(week);
    byId("week").replaceChildren(...week.map(({ day, weekday, kind, events }, i) => {
      const item = document.createElement("li");
      const words = document.createElement("div");
      const isUsual = [weekday, "Weekday"].includes(kind);
      words.append(Object.assign(document.createElement("strong"), { textContent: i === 0 ? "Today" : weekday }), ` day ${day}`);
      if (!isUsual) words.append(tag(kind));
      words.append(...events.map(({ name, start }) => tag(`${name}, ${clock(start)}`, true)));
      item.append(words);
      if (i > 0) item.append(goButton(day, events));
      return item;
    }));
  }
  const seen = JSON.stringify([reports, plan.id]);
  if (drawnReports !== seen) {
    drawnReports = seen;
    byId("reports-block").hidden = reports.length === 0;
    const open_ = new Set([...document.querySelectorAll("#reports details[open]")].map(({ id }) => id));
    byId("reports").replaceChildren(...[...reports].reverse().map((report, i) => {
      const box = drawReport(report);
      box.open = open_.has(box.id) || (i === 0 && open_.size === 0);
      return box;
    }));
  }
}

const tag = (text, isEvent) => Object.assign(textSpan(text), { className: isEvent ? "tag event" : "tag" });

// Move the clock to just before the first event of a day, or to 07:00.
function goButton(day, events) {
  const first = calendar.events.filter(({ id }) => events.some((event) => event.id === id))
    .map(({ start, arrive_over }) => start - arrive_over - 15);
  const minute = Math.max(0, Math.min(...first, first.length ? DAY : 7 * 60));
  const button = smallButton("Go to it", () => live.skipTo(((day - 1) * DAY + minute) * 60));
  button.className = "link";
  button.setAttribute("aria-label", `Move the clock to day ${day}`);
  return button;
}

function drawReport(report) {
  const box = document.createElement("details");
  box.className = "group";
  box.id = `report-${report.id}-${report.day}`;
  const summary = document.createElement("summary");
  summary.append(textSpan(`${report.name}, day ${report.day}`), textSpan(report.is_over ? "" : "Going on now"));
  const number = (value) => value.toLocaleString();
  const place = (id) => stopCalled(id)?.name ?? "a stop that has gone";
  const worst = Object.entries(report.turned_away_at).sort((a, b) => b[1] - a[1]).slice(0, 5);
  const inside = document.createElement("div");
  inside.append(figures([
    ["People at the event", number(report.people)],
    ["Came by public transport", number(report.came)],
    ["Went home by public transport", number(report.went_home)],
    ["Time to clear the crowd", report.cleared_min === null ? (report.is_over ? "Nobody went home this way" : "Not over yet") : `${Math.round(report.cleared_min)} min`],
    ["Longest queue", report.longest_queue ? `${number(report.longest_queue)} at ${place(report.longest_queue_at)}` : "None"],
    ["Gave up on the way there", number(report.missed_it)],
    ["Gave up on the way home", number(report.gave_up_home)],
    ...(report.stranded ? [["Left with nothing running", number(report.stranded)]] : []),
    ["Times somebody couldn't fit on", number(report.turned_away)],
  ]));
  if (worst.length) {
    inside.append(Object.assign(document.createElement("h3"), { textContent: "Left behind at" }),
      figures(worst.map(([id, people]) => [place(id), number(people)])));
  }
  box.append(summary, inside);
  return box;
}

// ---------------------------------------------------------------- the forms

function open(type, item, isNew = false) {
  form = { type, draft: structuredClone(item), isNew, picking: null };
  draw();
  byId("events").scrollTop = 0;
}

function close() {
  form = null;
  showStatus("");
  draw();
}

function openExample({ suits, weekday, ...example }) {
  // The best place for it: the kinds of place are in order, and so are the landmarks.
  const place = suits.flatMap((wanted) => location.places
    .filter(({ tag: kind, name }) => name && kind === wanted)
    .sort((a, b) => (a.landmark ?? 9) - (b.landmark ?? 9) || (b.area_m2 ?? 0) - (a.area_m2 ?? 0)))[0];
  open("event", {
    id: "", ...example, park_and_ride: null, place: place ? { name: place.name, lat: place.lat, lon: place.lon } : null,
    when: { day: null, lasts: 1, weekdays: [weekday] },
  }, true);
}

byId("new-event").addEventListener("click", () => open("event", {
  id: "", name: "", place: null, when: { day: nextDay(), lasts: 1, weekdays: [] }, start: 840, end: 1020, outside: 500, locals: 500,
  diverted: 50, by_train: 10, by_park_and_ride: 20, park_and_ride: null, arrive_over: 60, leave_over: 30, parking: 15,
}, true));

function drawForm() {
  const { type, draft, isNew } = form;
  const title = type === "usual" ? `Every ordinary ${draft.id}` : isNew ? (type === "event" ? "New event" : "New special day") : (draft.name ?? draft.kind.name);
  const heading = Object.assign(document.createElement("h2"), { textContent: title });
  byId("event-form").replaceChildren(heading, ...(type === "event" ? eventFields(draft) : dayFields(type, draft)));
}

// Every box writes straight to the draft. `label` can be left out if something else names it.
function field(label, input, unit = "") {
  const box = document.createElement("div");
  box.className = "setting";
  input.id ||= `field-${label.toLowerCase().replace(/\W+/g, "-")}`;
  const line = document.createElement("div");
  line.className = "amount";
  line.append(input, ...(unit ? [textSpan(unit)] : []));
  box.append(Object.assign(document.createElement("label"), { htmlFor: input.id, textContent: label }), line);
  return box;
}

function numberBox(item, key, most, step = 1, after = () => {}) {
  const input = Object.assign(document.createElement("input"), { type: "number", min: 0, max: most, step, value: item[key] });
  input.addEventListener("input", () => {
    if (input.value !== "") item[key] = Math.min(most, Math.max(0, Math.round(Number(input.value))));
    after();
  });
  input.addEventListener("change", () => { input.value = item[key]; });
  return input;
}

function timeBox(minute, set) {
  const input = Object.assign(document.createElement("input"), { type: "time", value: clock(minute) });
  input.addEventListener("change", () => { if (input.value) set(minutesOf(input.value)); });
  return input;
}

const note = (text) => Object.assign(document.createElement("p"), { className: "hint", textContent: text });

function row(fields) {
  const element = document.createElement("div");
  element.className = "pair";
  element.append(...fields);
  return element;
}

function more(title, contents) {
  const box = document.createElement("details");
  box.className = "group";
  const summary = document.createElement("summary");
  summary.append(textSpan(title), textSpan(""));
  const inside = document.createElement("div");
  inside.append(...contents);
  box.append(summary, inside);
  box.open = form.opened?.has(title) ?? false;
  box.addEventListener("toggle", () => {
    if (!form) return;
    form.opened ??= new Set();
    if (box.open) form.opened.add(title); else form.opened.delete(title);
  });
  return box;
}

function eventFields(draft) {
  const name = Object.assign(document.createElement("input"), { value: draft.name, maxLength: 60, placeholder: "Such as All-Ireland semi-final" });
  name.addEventListener("input", () => { draft.name = name.value; });

  const mix = note("");
  const showMix = () => {
    const driving = 100 - draft.by_train - draft.by_park_and_ride;
    mix.textContent = driving < 0 ? "These add up to more than 100%."
      : `The other ${driving}% drive all the way, so they never use your network.`;
  };
  showMix();
  const crowd = note("");
  const showCrowd = () => {
    const diverted = Math.round(draft.locals * draft.diverted / 100);
    crowd.textContent = `${(draft.outside + draft.locals).toLocaleString()} people in all. ${diverted.toLocaleString()} residents go instead of shopping or a leisure trip.`;
  };
  showCrowd();

  const automatic = "By the stop furthest from the event";
  return [
    field("Name", name), placeField("Where", "place", "Type a name, or pick it on the map"),
    ...whenFields(draft.when, false),
    row([field("Starts", timeBox(draft.start, (minute) => {
      const length = draft.end - draft.start;
      draft.start = minute;
      draft.end = minute + length;
      drawForm();
    })), field("Ends", timeBox(draft.end, (minute) => { draft.end = minute > draft.start ? minute : minute + DAY; }))]),
    row([field("People from outside", numberBox(draft, "outside", 500_000, 100, showCrowd)), field("Residents who go", numberBox(draft, "locals", 500_000, 100, showCrowd))]),
    field("Residents diverted from another trip", numberBox(draft, "diverted", 100, 5, showCrowd), "% of them"), crowd,
    more("How people get there", [
      field("From outside, by train", numberBox(draft, "by_train", 100, 5, showMix), "%"),
      field("From outside, by park and ride", numberBox(draft, "by_park_and_ride", 100, 5, showMix), "%"), mix,
      placeField("Park and ride", "park_and_ride", automatic),
      field("Extra trouble parking at the event", numberBox(draft, "parking", 240, 5), "minutes"),
    ]),
    more("How they arrive and leave", [
      field("They arrive during the last", numberBox(draft, "arrive_over", 600, 5), "min before it"),
      field("Everyone has left within", numberBox(draft, "leave_over", 600, 5), "min of the end"),
    ]),
    buttons("Save", () => save(draft), [smallButton("Start it now", () => startNow(draft))]),
    note("Start it now sends the first people on their way at once, whatever the time is."),
  ];
}

// So that "St Kierans" finds "Saint Kieran's College".
const simplify = (name) => name.toLowerCase().replace(/['’.]/g, "").replace(/\bst\b/g, "saint").replace(/\s+/g, " ").trim();

// The best-known place whose name contains the words, preferring an exact match.
function findPlace(wanted) {
  const rank = ({ name, landmark }) => (simplify(name) === wanted ? 0 : 10) + (landmark ?? 4) + name.length / 1000;
  return location.places.filter(({ name }) => name && simplify(name).includes(wanted)).sort((a, b) => rank(a) - rank(b))[0];
}

// A box for a place's name, with suggestions, and a button for picking it on the map.
function placeField(label, key, placeholder) {
  const { draft } = form;
  const input = Object.assign(document.createElement("input"), { value: draft[key]?.name ?? "", placeholder });
  input.setAttribute("list", "place-names");
  input.addEventListener("change", () => {
    const wanted = simplify(input.value);
    const found = wanted && findPlace(wanted);
    if (found) {
      draft[key] = { name: found.name, lat: found.lat, lon: found.lon };
      input.value = found.name;
    }
    else if (!wanted) draft[key] = null;
    else if (draft[key]) draft[key] = { ...draft[key], name: input.value.trim() };      // a name for the picked spot
    else {
      input.value = "";
      showStatus("That place isn't on the map. Choose one from the list, or pick it on the map.", "warning");
      return;
    }
    showStatus("");
    drawEvents([draft]);
    if (found) showPlace(found);
  });
  const isPicking = form.picking === key;
  const pick = smallButton(isPicking ? "Click the map…" : "Pick", () => {
    form.picking = isPicking ? null : key;
    drawForm();
  });
  pick.setAttribute("aria-pressed", isPicking);
  pick.setAttribute("aria-label", `Pick ${label.toLowerCase()} on the map`);
  const box = field(label, input);
  box.classList.add("place");
  box.querySelector(".amount").append(pick);
  return box;
}

// The map was clicked in the Events tab.
export function click({ lat, lon }) {
  if (!form?.picking) return;
  const squeeze = Math.cos(lat * Math.PI / 180);
  const away = (place) => Math.hypot(place.lat - lat, (place.lon - lon) * squeeze) * 111_195;
  const near = location.places.filter(({ name }) => name).map((place) => [away(place) + (place.landmark ?? 4) * 5, place])
    .sort((a, b) => a[0] - b[0])[0];
  form.draft[form.picking] = { name: near && away(near[1]) < NEAR_M ? near[1].name : "Chosen spot", lat, lon };
  form.picking = null;
  draw();
}

function whenFields(when, canLast) {
  const isWeekly = when.day === null;
  const box = document.createElement("div");
  box.className = "setting";
  const group = document.createElement("div");
  group.className = "switch";
  group.setAttribute("role", "group");
  group.setAttribute("aria-label", "How often");
  for (const [text, weekly] of [["One time", false], ["Every week", true]]) {
    const button = smallButton(text, () => {
      if (weekly === isWeekly) return;
      if (weekly) Object.assign(when, { weekdays: [((when.day ?? 1) - 1) % 7], day: null });
      else Object.assign(when, { day: soonest(when.weekdays), weekdays: [] });
      drawForm();
    });
    button.setAttribute("aria-pressed", weekly === isWeekly);
    group.append(button);
  }
  box.append(Object.assign(textSpan("When"), { className: "label" }), group);
  if (isWeekly) {
    const days = document.createElement("div");
    days.className = "weekdays";
    days.append(...WEEKDAYS.map((name, i) => {
      const button = smallButton(name.slice(0, 2), () => {
        when.weekdays = when.weekdays.includes(i) ? when.weekdays.filter((day) => day !== i) : [...when.weekdays, i].sort();
        drawForm();
      });
      button.setAttribute("aria-pressed", when.weekdays.includes(i));
      button.setAttribute("aria-label", name);
      return button;
    }));
    box.append(days);
    return [box];
  }
  const weekday = textSpan("");
  const show = () => { weekday.textContent = WEEKDAYS[((when.day || 1) - 1) % 7]; };
  show();
  const day = field("On day", numberBox(when, "day", 100_000, 1, show));
  day.querySelector(".amount").append(weekday);
  return [box, canLast ? row([day, field("Lasts", numberBox(when, "lasts", 366), "days")]) : day];
}

// The next day that is one of these weekdays.
function soonest(weekdays) {
  let day = nextDay();
  while (weekdays.length && !weekdays.includes((day - 1) % 7)) day += 1;
  return day;
}

function dayFields(type, draft) {
  const { kind } = draft;
  const name = Object.assign(document.createElement("input"), { value: kind.name, maxLength: 60 });
  name.addEventListener("input", () => { kind.name = name.value; });
  const late = Object.assign(document.createElement("input"), { type: "checkbox", checked: kind.weekend_hours });
  late.addEventListener("change", () => { kind.weekend_hours = late.checked; });
  const lateRow = document.createElement("label");
  lateRow.className = "layer";
  lateRow.append(late, "People go out later, as they do at weekends");
  return [
    ...(type === "day" ? [field("Name", name), ...whenFields(draft.when, true)] : []),
    Object.assign(document.createElement("h3"), { textContent: "Trips, compared with a typical weekday" }),
    ...examples.purposes.map(({ id, label }) => {
      const number = numberBox(kind.factors, id, 1000, 5);
      const slider = Object.assign(document.createElement("input"), { type: "range", min: 0, max: 300, step: 5, value: kind.factors[id] });
      slider.setAttribute("aria-label", `${label}, percentage`);
      slider.addEventListener("input", () => {
        kind.factors[id] = Number(slider.value);
        number.value = slider.value;
      });
      number.addEventListener("input", () => { slider.value = number.value; });
      const box = field(label, number, "%");
      box.classList.add("factor");
      box.querySelector(".amount").prepend(slider);
      return box;
    }),
    lateRow,
    buttons("Save", () => save(draft)),
  ];
}

function buttons(text, action, others = []) {
  const { type, isNew, draft } = form;
  const element = document.createElement("div");
  element.className = "row form-buttons";
  const main = smallButton(text, action);
  main.className = "main-action";
  element.append(main, ...others);
  if (!isNew && type !== "usual") element.append(binButton("Delete this", () => change((copy) => {
    const list = type === "event" ? copy.events : copy.special;
    list.splice(list.findIndex(({ id }) => id === draft.id), 1);
  }), "Delete"));
  element.append(smallButton("Cancel", close));
  return element;
}

function save(draft) {
  const { type } = form;
  if (type === "event" && !draft.place) return showStatus("Choose where the event is.", "warning");
  return change((copy) => {
    if (type === "usual") copy.usual[draft.id] = draft.kind;
    else {
      const list = type === "event" ? copy.events : copy.special;
      put(list, { ...draft, id: draft.id || newId(list, type === "event" ? "e" : "d") });
    }
  });
}

// Hold an event as soon as people can get there. A weekly one is copied, so it still repeats.
async function startNow(draft) {
  if (!draft.place) return showStatus("Choose where the event is.", "warning");
  const starts = Math.ceil(live.now() / 60) + draft.arrive_over + 2;
  const length = draft.end - draft.start, start = starts % DAY;
  const event = { ...draft, start, end: start + length, when: { day: Math.floor(starts / DAY) + 1, lasts: 1, weekdays: [] } };
  const done = await change((copy) => put(copy.events, { ...event, id: draft.id && draft.when.day !== null ? draft.id : newId(copy.events, "e") }));
  if (done) showStatus(`People are on their way. ${draft.name} starts at ${clock(start)}.`);
}

// ----------------------------------------------------------------

export function listPlaces(opened) {
  const names = [...new Set([...opened.places].sort((a, b) => (a.landmark ?? 9) - (b.landmark ?? 9)).map(({ name }) => name).filter(Boolean))];
  byId("place-names").replaceChildren(...names.map((value) => Object.assign(document.createElement("option"), { value })));
}

live.onTick(drawLive);
onScreenChange((now, before) => {
  if (now.mode === before.mode) return;
  if (now.mode !== "events") form = null;
  drawnWeek = drawnReports = "";
  draw();
});
