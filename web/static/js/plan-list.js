// The list of plans under the green sign: opening, adding, copying, renaming and deleting.

import * as api from "./api.js";
import { change, deleteOpenPlan, network, onPlanChange, open, plan, run } from "./plan.js";
import { byId, count, smallButton, textSpan } from "./ui.js";

onPlanChange(() => {
  byId("plan-form").hidden = true;
  byId("plan-list").replaceChildren(...plan.all.map(({ id, name, routes }) => {
    const item = document.createElement("li");
    const isOpen = id === plan.id;
    const button = smallButton("", () => run(() => open(id)));
    // The open plan may have changed since the list was fetched.
    button.append(isOpen ? network().name : name, textSpan(count(isOpen ? network().routes.length : routes, "route")));
    button.setAttribute("aria-current", isOpen);
    item.append(button);
    return item;
  }));
});

async function add(name, copyOf) {
  const { id } = await api.addNetwork(plan.locationId, name, copyOf);
  await open(id);
}

const buttons = {
  "new-plan": () => ask("Name of the new plan", "Add", (name) => add(name), ""),
  "copy-plan": () => ask("Name of the copy", "Copy", (name) => add(name, plan.id), `${network().name} copy`),
  "rename-plan": () => ask("New name", "Rename", (name) => change((copy) => { copy.name = name; }), network().name),
  "delete-plan": () => ask(`Delete ${network().name} and all its routes?`, "Delete", deleteOpenPlan),
};
for (const [id, action] of Object.entries(buttons)) {
  byId(id).addEventListener("click", () => { if (plan.answer) action(); });
}

// Show a small form under the list. With no name to give, it is just a question.
function ask(question, buttonText, action, name) {
  const form = byId("plan-form");
  const label = Object.assign(document.createElement("label"), { textContent: question });
  const row = Object.assign(document.createElement("div"), { className: "row" });
  const input = Object.assign(document.createElement("input"), { id: "plan-name", value: name ?? "", maxLength: 60, required: true });
  const close = () => { form.hidden = true; };
  if (name !== undefined) {
    label.htmlFor = input.id;
    row.append(input);
  }
  row.append(Object.assign(document.createElement("button"), { textContent: buttonText }), smallButton("Cancel", close));
  form.replaceChildren(label, row);
  form.hidden = false;
  form.onsubmit = (event) => {
    event.preventDefault();
    close();
    run(() => action(input.value.trim()));
  };
  form.querySelector("input, button").focus();
}
