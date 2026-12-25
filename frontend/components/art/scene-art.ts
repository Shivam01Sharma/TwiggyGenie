/**
 * The street of the tracking scene, taken from docs/design/mockup.html.
 * Constant markup from a fixed seed. The restaurant's name is drawn by React, not here.
 */
let seed = 7;
const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const list = (n: number, draw: (i: number) => string) =>
  Array.from({ length: n }, (_, i) => draw(i)).join("");

function windows(x: number, y: number, w: number, h: number): string {
  let out = "";
  for (let a = x + 16; a < x + w - 24; a += 36)
    for (let b = y + 18; b < y + h - 60; b += 42)
      out += `<rect x="${a}" y="${b}" width="18" height="24" rx="2" fill="${random() > 0.45 ? "#ffe2a0" : "#0003"}"/>`;
  return out;
}

export const FAR = (() => {
  let out = "";
  for (let x = -100; x < 2100;) {
    const w = 60 + random() * 90;
    const h = 90 + random() * 170;
    out += `<rect x="${x}" y="${430 - h}" width="${w}" height="${h}" fill="#c96f55"/>`;
    if (random() > 0.6)
      out += `<path d="M${x + w / 2 - 20} ${430 - h}a20 24 0 0 1 40 0Z" fill="#c96f55"/>`;
    x += w + 4;
  }
  return out;
})();

const WALLS = ["#c8553d", "#e08e45", "#3f7d6e", "#b5476b", "#4a6fa5", "#d6a645"];
export const HOUSES = (() => {
  let out = "";
  for (let x = 560, n = 0; x < 2560; n++) {
    const w = 130 + random() * 90;
    const h = 140 + random() * 120;
    const wall = WALLS[n % 6];
    const y = 450 - h;
    out += `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${wall}"/><rect x="${x + w * 0.78}" y="${y}" width="${w * 0.22}" height="${h}" fill="#0002"/>${windows(x, y, w, h)}<rect x="${x + 12}" y="404" width="${w - 24}" height="46" fill="#26332b"/><path d="M${x + 4} 404h${w - 8}l-10-20h${-(w - 28)}Z" fill="#fff6e0"/>`;
    for (let s = x + 14; s < x + w - 26; s += 28)
      out += `<path d="M${s} 384h14v20h-14Z" fill="${wall}"/>`;
    x += w + 14;
    if (random() > 0.45) {
      const leaves = [-70, -35, 0, 180, 215, 250].map(
        (r) =>
          `<path transform="translate(${x + 30} 300) rotate(${r})" d="M0 0Q34-22 66 8 32-4 0 0Z" fill="#2f7f40"/>`,
      );
      out += `<path d="M${x + 26} 450q-6-80 4-150" stroke="#6b4a2c" stroke-width="9" fill="none"/>${leaves.join("")}`;
      x += 70;
    }
  }
  return out;
})();

export const SKY = `<rect width="1200" height="560" fill="url(#sky)"/><circle cx="830" cy="230" r="66" fill="#fff0c2"/><rect class="s-night" width="1200" height="560" fill="url(#nsky)"/><g class="s-night">${list(40, () => `<circle cx="${random() * 1200}" cy="${random() * 230}" r="${1 + random() * 1.6}" fill="#fff"/>`)}<circle cx="780" cy="180" r="34" fill="#fff6e0"/><circle cx="794" cy="172" r="30" fill="#1c2b42"/></g>`;

export const ROAD = `<rect class="s-night s-dusk" width="1200" height="560" fill="#14243a"/><rect y="450" width="1200" height="110" fill="#3b4147"/><rect y="450" width="1200" height="14" fill="#a79c8b"/>`;

export const KITCHEN_WALLS = `<rect x="-150" y="-250" width="330" height="250" fill="#e9dcc0"/><rect x="126" y="-250" width="54" height="250" fill="#cdbb95"/><path d="M-170-250h370l-22-34h-326Z" fill="#9c2a1d"/>${list(4, (i) => `<circle class="s-smoke" style="animation-delay:${-i * 0.55}s" cx="83" cy="-346" r="12" fill="#fffdf8"/>`)}<rect x="70" y="-340" width="26" height="70" fill="#7a5a43"/><rect x="-130" y="-238" width="236" height="48" rx="6" fill="#1b4d37"/>`;

export const KITCHEN_WINDOW = `<rect x="-120" y="-162" width="180" height="100" fill="#5a2c14"/><rect class="s-glow" x="-120" y="-162" width="180" height="100" fill="#ffc861"/><g transform="translate(-30 -62)"><path d="M-24 0q0-42 24-42t24 42Z" fill="#fffdf8"/><circle cy="-52" r="14" fill="#b9774a"/><path d="M-13-58q-10-22 6-22 7-9 14 0 16 0 6 22Z" fill="#fffdf8"/><path d="M24-22h20" stroke="#26332b" stroke-width="6"/><path d="M40-28h38q-3 16-19 16T40-28Z" fill="#26332b"/><path class="s-toss" d="M46-32q12-7 26 0Z" fill="#f0a12b"/></g><g class="s-shutter"><rect x="-120" y="-162" width="180" height="100" fill="#7b877f"/><path d="M-120-146h180M-120-130h180M-120-114h180M-120-98h180M-120-82h180" stroke="#59645b" stroke-width="4"/></g><path d="M-130-62h200v14h-200Z" fill="#8a5b34"/><rect x="82" y="-122" width="44" height="122" fill="#6b3a1c"/>`;

export const HOME = `<rect x="-130" y="-190" width="290" height="190" fill="#f3e3c3"/><rect x="110" y="-190" width="50" height="190" fill="#d8c294"/><path d="M-156-190 15-290 186-190Z" fill="#a5371b"/><path d="M15-290 186-190h-60Z" fill="#7d2612"/><rect x="50" y="-140" width="56" height="50" fill="#ffe2a0"/><path d="M78-140v50M50-115h56" stroke="#a5371b" stroke-width="5"/><rect x="-70" y="-126" width="66" height="126" fill="#ffd27a"/><g transform="translate(-37 0)"><path d="M-14 0v-52q0-16 14-16t14 16V0Z" fill="#b5476b"/><circle cy="-82" r="13" fill="#b9774a"/><path d="M-14-80q-2-18 14-18t14 18q-6-12-14-11-10 0-14 11Z" fill="#1d1512"/><path class="s-wave" d="M12-56l20-26" stroke="#b9774a" stroke-width="8" stroke-linecap="round"/></g><g class="s-door"><rect x="-70" y="-126" width="66" height="126" fill="#1b4d37"/><circle cx="-16" cy="-60" r="4" fill="#f0a12b"/></g><path d="M-90-140q53 26 106 0" stroke="#f0a12b" stroke-width="8" stroke-dasharray="2 11" stroke-linecap="round" fill="none"/>`;

export const LAMPS = list(
  8,
  (i) =>
    `<g transform="translate(${480 + i * 300} 462)"><path d="M0 0V-150q0-16 26-16" stroke="#26332b" stroke-width="6" fill="none"/><path class="s-night s-beam" d="M26-160-20 0H92Z" fill="#ffe2a0"/><circle cx="28" cy="-162" r="7" fill="#ffe2a0"/></g>`,
);

export const RICKSHAW = `<circle cx="-30" cy="0" r="12" fill="#17211b"/><circle cx="34" cy="0" r="12" fill="#17211b"/><path d="M-52-6V-44q0-24 24-24h42q20 0 28 30l10 16v16Z" fill="#2f7f40"/><path d="M-52-40q0-28 24-28h42q18 0 27 28Z" fill="#f3c12f"/><path d="M-36-38h26v20h-26ZM0-38h32l8 20H0Z" fill="#dff0ee"/>`;
