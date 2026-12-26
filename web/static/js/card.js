// The card on the left that describes whatever was clicked on the map.

import { byId, smallButton } from "./ui.js";

let whenClosed = () => {};

// Show a card. `close` is called if the person closes it.
export function showCard(title, contents, close) {
  whenClosed = close;
  const heading = document.createElement("h2");
  heading.append(title);
  const closeButton = smallButton("Close", () => whenClosed());
  closeButton.className = "link";
  const top = document.createElement("div");
  top.className = "title-row";
  top.append(heading, closeButton);
  byId("card").replaceChildren(top, ...contents);
  byId("card").classList.remove("wide");
  byId("card").hidden = false;
}

export function hideCard() {
  byId("card").hidden = true;
}
