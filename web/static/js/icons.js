// The small white symbols on landmarks and stops, drawn as SVG on a 24 by 24 grid.

const SYMBOLS = {
  shop: '<path d="M6 9h12l-1 10H7z"/><path d="M9 11V8a3 3 0 0 1 6 0v3" fill="none" stroke="white" stroke-width="1.8"/>',
  office: '<path d="M7 5h10v14h-3.5v-3h-3v3H7z"/><path d="M9 8h2v2H9zM13 8h2v2h-2zM9 12h2v2H9zM13 12h2v2h-2z" class="cut"/>',
  industry: '<path d="M5 19V10l5 3v-3l5 3V5h4v14z"/>',
  leisure: '<path d="M12 4.5l2.2 4.8 5.3.6-3.9 3.6 1 5.2-4.6-2.6-4.6 2.6 1-5.2-3.9-3.6 5.3-.6z"/>',
  health: '<path d="M10 5h4v5h5v4h-5v5h-4v-5H5v-4h5z"/>',
  education: '<path d="M12 6l9 4-9 4-9-4z"/><path d="M7 13.5v3c2.8 2 7.2 2 10 0v-3l-5 2.2z"/>',
  transport: '<path d="M7 5h10a1.5 1.5 0 0 1 1.5 1.5v8A2.5 2.5 0 0 1 16 17H8a2.5 2.5 0 0 1-2.5-2.5v-8A1.5 1.5 0 0 1 7 5zM8 17l-2 3h2l1.5-3zM16 17l2 3h-2l-1.5-3z"/><path d="M7.5 7.5h9V11h-9z" class="cut"/>',
  bus: '<path d="M6 5h12v11.5h-1.5V19h-2.500v-2.500h-4V19H7.500v-2.500H6z"/><path d="M7.8 7h8.400v4.500H7.800z" class="cut"/>',
};

const SIZE = 24;
const SCALE = 3;        // drawn larger than needed so they stay sharp on good screens

// Make every icon the map needs: icon name -> { symbol, color, square }.
export async function addIcons(map, icons) {
  await Promise.all(Object.entries(icons).map(async ([name, { symbol, color, square }]) => {
    const back = square ? `<rect x="1" y="1" width="22" height="22" rx="5"` : `<circle cx="12" cy="12" r="11"`;
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${SIZE * SCALE}" height="${SIZE * SCALE}" viewBox="0 0 24 24">
      <style>.cut { fill: ${color} }</style>
      ${back} fill="${color}" stroke="white" stroke-width="1.6"/>
      <g fill="white" transform="translate(12 12) scale(.72) translate(-12 -12)">${SYMBOLS[symbol]}</g></svg>`;
    const image = new Image();
    image.src = `data:image/svg+xml,${encodeURIComponent(svg)}`;
    await image.decode();
    map.addImage(name, image, { pixelRatio: SCALE });
  }));
}
