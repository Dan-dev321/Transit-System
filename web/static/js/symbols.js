// The line drawings on buttons, on a 24 by 24 grid. In index.html, data-icon="bin" asks for one.
// (icons.js draws the symbols on the map.)

const LINES = {
  eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
  pencil: '<path d="M4 20l1-4.5L16.5 4a2.1 2.1 0 0 1 3 0l.5.5a2.1 2.1 0 0 1 0 3L8.5 19z"/><path d="M14.5 6l3.5 3.5"/>',
  calendar: '<rect x="4" y="5.5" width="16" height="15" rx="2"/><path d="M4 10.5h16M8.5 3v4M15.5 3v4M8 14.5h3v2.5H8z"/>',
  play: '<path d="M7 4.5v15L19.5 12z" fill="currentColor"/>',
  pause: '<path d="M8.5 5v14M15.5 5v14" stroke-width="4" stroke-linecap="butt"/>',
  skip: '<path d="M4 5.5v13L13 12zM13 5.5v13L20 12z"/>',
  undo: '<path d="M8.5 5L4 9.5 8.5 14M4 9.5h9.5a5.5 5.5 0 0 1 0 11H9"/>',
  chart: '<path d="M4 20.5h16M6.5 17v-5M12 17V5M17.5 17V9" stroke-width="2.6"/>',
  gear: '<path d="M10.3 5.5L10.5 2.8L13.5 2.8L13.7 5.5L15.3 6.2L17.5 4.5L19.5 6.5L17.8 8.6L18.5 10.3L21.2 10.5L21.2 13.5L18.5 13.7L17.8 15.3L19.5 17.5L17.5 19.5L15.3 17.8L13.7 18.5L13.5 21.2L10.5 21.2L10.3 18.5L8.6 17.8L6.5 19.5L4.5 17.5L6.2 15.4L5.5 13.7L2.8 13.5L2.8 10.5L5.5 10.3L6.2 8.6L4.5 6.5L6.5 4.5L8.6 6.2z"/><circle cx="12" cy="12" r="3"/>',
  layers: '<path d="M12 3.5l9 5-9 5-9-5zM3 13l9 5 9-5"/>',
  people: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-4 2.700-6.5 6.5-6.5s6.5 2.5 6.5 6.5M16 4.800a3.5 3.5 0 0 1 0 6.400M17.5 13.800c2.5.7 4 3 4 6.2"/>',
  bin: '<path d="M4 6.5h16M9 6.5V4h6v2.5M6 6.5l1 14h10l1-14M10 10.5v6M14 10.5v6"/>',
  down: '<path d="M6 9.5l6 6 6-6"/>',
};

export function symbol(name) {
  const holder = document.createElement("span");
  holder.className = "symbol";
  holder.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${LINES[name]}</svg>`;     // only ever our own drawings
  return holder;
}

for (const element of document.querySelectorAll("[data-icon]")) element.prepend(symbol(element.dataset.icon));
