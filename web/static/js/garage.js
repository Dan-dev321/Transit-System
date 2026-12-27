// The garage: the types of vehicle that a plan's routes can use.

import { change, modeOf, network, plan, run, vehicleCalled } from "./plan.js";
import { badge, binButton, byId, inputBox, redraw, smallButton, textSpan } from "./ui.js";

// The limits are the same as those in transit/vehicles.py.
const NUMBERS = [
  { id: "seats", label: "Seats", least: 1, most: 1500, step: 1 },
  { id: "standing", label: "Room to stand", least: 0, most: 1500, step: 1 },
  { id: "litres_per_100km", label: "Fuel for 100 km", unit: "litres", least: 0, most: 500, step: 1 },
  { id: "kwh_per_100km", label: "Electricity for 100 km", unit: "kWh", least: 0, most: 20_000, step: 10 },
  { id: "repairs_per_km", label: "Repairs and tyres", unit: "€ a km", least: 0, most: 100, step: 0.05 },
  { id: "cost_per_day", label: "Owning one", unit: "€ a day", least: 0, most: 100_000, step: 5 },
  { id: "top_speed_kph", label: "Top speed", unit: "km/h", least: 5, most: 400, step: 5 },
  { id: "doors", label: "Doors to get on by", least: 1, most: 100, step: 1 },
  { id: "seconds_at_stop", label: "Time at each stop", unit: "seconds", least: 0, most: 600, step: 5 },
];

let usual = [];                 // what every new plan starts with, from the server
export const setUsualGarage = (vehicles) => { usual = vehicles; };

// The vehicle that a new route starts with. It may not be in the garage yet.
export const vehicleOf = (mode) => network().garage.find((vehicle) => vehicle.mode === mode) ?? structuredClone(usual.find((vehicle) => vehicle.mode === mode));

const opened = new Set();       // ids of the vehicles whose numbers are showing

export function drawGarage() {
  const garage = byId("garage");
  redraw(garage, () => garage.replaceChildren(
    Object.assign(document.createElement("p"), { className: "hint", textContent: `The vehicles that routes in ${network().name} can use.` }),
    ...network().garage.map(drawVehicle),
    // Older plans were made before some of these existed, and others may have been removed.
    ...usual.filter(({ id }) => !vehicleCalled(id)).map((vehicle) => smallButton(`Add ${/^[aeiou]/i.test(vehicle.name) ? "an" : "a"} ${vehicle.name.toLowerCase()}`,
      () => run(() => change((copy) => copy.garage.push(structuredClone(vehicle)))))),
    smallButton("Add your own", addVehicle),
  ));
}

const changeVehicle = (id, edit) => run(() => change((copy) => edit(vehicleCalled(id, copy))));

function drawVehicle(vehicle) {
  const { id, name, seats, standing } = vehicle;
  const box = document.createElement("details");
  box.className = "vehicle";
  box.open = opened.has(id);
  box.addEventListener("toggle", () => { if (box.open) opened.add(id); else opened.delete(id); });

  const summary = document.createElement("summary");
  const users = network().routes.filter((route) => route.shifts.some(({ vehicle: used }) => used === id));
  const list = document.createElement("span");
  list.className = "badges";
  list.append(...users.map((route) => badge(route)));
  summary.append(textSpan(name), textSpan(`Room for ${seats + standing}`), list);

  const title = inputBox({ id: `${id}-name`, value: name, maxLength: 40 }, (text, input) => {
    input.value = text.trim() || name;
    changeVehicle(id, (copy) => { copy.name = text.trim() || name; });
  });
  title.setAttribute("aria-label", "Name of the vehicle");
  const onTracks = modeOf(vehicle).runs_on === "tracks";
  const rows = NUMBERS.filter((number) => !(onTracks && number.id === "litres_per_100km")).map(({ id: number, label, unit = "", least, most, step }) => {
    const row = document.createElement("div");
    row.className = "setting";
    const input = inputBox({ type: "number", id: `${id}-${number}`, min: least, max: most, step, value: vehicle[number] }, (text, target) => {
      const typed = text === "" ? vehicle[number] : Number(text);
      const wanted = Math.min(most, Math.max(least, step === 1 ? Math.round(typed) : typed));
      target.value = wanted;
      changeVehicle(id, (copy) => { copy[number] = wanted; });
    });
    const amount = document.createElement("div");
    amount.className = "amount";
    amount.append(input, textSpan(unit));
    row.append(Object.assign(document.createElement("label"), { htmlFor: input.id, textContent: label }), amount);
    return row;
  });

  box.append(summary, title, kindChoice(vehicle, users.length > 0), ...rows);
  if (users.length) {
    box.append(Object.assign(document.createElement("p"), { className: "hint", textContent: "To remove it, first give its routes another vehicle." }));
  } else if (network().garage.length > 1) {
    box.append(binButton(`Remove ${name}`, () => run(() => change((copy) => {
      copy.garage = copy.garage.filter((other) => other.id !== id);
    })), "Remove"));
  }
  return box;
}

// A vehicle in use can't change between road and tracks, so its kind is fixed.
function kindChoice({ id, mode }, isUsed) {
  const row = document.createElement("div"), select = document.createElement("select");
  row.className = "setting";
  select.id = `${id}-mode`;
  select.disabled = isUsed;
  select.append(...plan.answer.modes.map((other) => Object.assign(document.createElement("option"), { value: other.id, textContent: other.label, selected: other.id === mode })));
  select.addEventListener("change", () => changeVehicle(id, (copy) => { copy.mode = select.value; }));
  const amount = document.createElement("div");
  amount.className = "amount";
  amount.append(select);
  row.append(Object.assign(document.createElement("label"), { htmlFor: select.id, textContent: "Kind" }), amount);
  return row;
}

function addVehicle() {
  run(async () => {
    const { garage } = network();
    const numbers = garage.map(({ id }) => Number(id.replace("v", "")) || 0);
    const id = `v${Math.max(0, ...numbers) + 1}`;
    opened.add(id);
    await change((copy) => copy.garage.push({ ...copy.garage[0], id, name: "New vehicle" }));
  });
}
