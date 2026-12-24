// ---------------------------------------------------------------------------
// The header's scene: a house, the mast that carries its messages and a phone that gets them; a storm while the
// Internet is down
// ---------------------------------------------------------------------------
import { BACKDROP, GRADIENTS, GROUND_TILE, OBJECTS, WALL_TILE } from "./scene-art.js";

// Drawn by day in a 520 × 90 box, whose right half holds the scene and whose 10 px ground is at its bottom. What never
// moves (scene-art.js) ships as images set in the style sheet: the wall and the ground repeat over any width, the
// objects are anchored to the right edge. What moves or tells the state is drawn over them in a light inline SVG, without
// ids: several cards share a page safely. Every animation lasts a divisor of 6 s, so that a 6 s recording loops.
export const SCENE_W = 520;

// A colour by night: the wall (`back`) and the skies go deep blue, the objects are only dimmed, their whites a bit more.
export const nightColour = (hex, back) => {
  const rgb = [1, 3, 5].map((i) => Number.parseInt(hex.slice(i, i + 2), 16));
  const light = (rgb[0] + rgb[1] + rgb[2]) / 3;
  const sky = rgb[2] - rgb[0] > 22 && light > 172;
  const [keep, to, mix] = back || sky ? [0.3, [22, 36, 70], 0.42] : [light > 205 ? 0.62 : 0.7, [26, 36, 62], 0.13];
  return `#${rgb.map((v, i) => Math.round(v * keep * (1 - mix) + to[i] * mix).toString(16).padStart(2, "0")).join("")}`;
};
const tone = (svg, night, back = false) => (night ? svg.replace(/#[0-9a-f]{6}\b/gi, (hex) => nightColour(hex, back)) : svg);

// The text and line settings every drawing shares.
const PEN = 'stroke-linecap="round" stroke-linejoin="round" font-family="Roboto,Arial,sans-serif" font-weight="700" text-anchor="middle"';
const image = (width, height, body) => {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"><g ${PEN}>${body}</g></svg>`;
  return `url("data:image/svg+xml,${svg.replace(/"/g, "'").replace(/[%#<>]/g, encodeURIComponent)}")`;
};
const tile = ({ width, back, front }, height, night) => `${image(width, height, tone(back, night, true) + tone(front, night))} right 0 top 0 / ${width}px ${height}px repeat-x`;

// While the Internet is down, the sky is that of a storm.
const STORM = { "#86cbf3": "#76889c", "#c4e6f8": "#a9b7c5", "#f1f9fd": "#dde4ea", "#ffffff": "#aab6c2" };
const sky = (svg, state) => (state === "backup" ? svg.replace(/#86cbf3|#c4e6f8|#f1f9fd|#ffffff/g, (hex) => STORM[hex]) : svg);

const sheets = new Map();
// The style rules of the images, set apart from the header: they are long and change only with the state and the night.
export const sceneStyle = (state, night) => {
  const key = `${state} ${night}`;
  if (!sheets.has(key)) {
    const objects = `<defs>${GRADIENTS}</defs>${OBJECTS.map((part) => part[state] ?? part).join("")}`;
    sheets.set(
      key,
      `  .banner { background: ${tile({ ...WALL_TILE, back: sky(WALL_TILE.back, state) }, 80, night)}; }
  .scene-art { background: ${image(SCENE_W, 80, tone(sky(BACKDROP, state), night, true) + tone(objects, night))} 0 0 / ${SCENE_W}px 80px no-repeat; }
  .strip { background: ${tile(GROUND_TILE, 10, night)}; }`,
    );
  }
  return sheets.get(key);
};

const line = (d, stroke, w, extra = "") => `<path d="${d}" fill="none" stroke="${stroke}" stroke-width="${w}"${extra}/>`;

const SUN = `<g class="sun"><path d="${Array.from({ length: 12 }, (_, i) => {
  const [c, s] = [Math.cos((i * Math.PI) / 6), Math.sin((i * Math.PI) / 6)];
  const far = i % 2 ? 9.9 : 8.6;
  return `M${(300 + 6.9 * c).toFixed(1)} ${(11 + 6.9 * s).toFixed(1)}L${(300 + far * c).toFixed(1)} ${(11 + far * s).toFixed(1)}`;
}).join("")}" fill="none" stroke="#ffd45c" stroke-width="1"/></g><circle cx="300" cy="11" r="5" fill="#ffd25e"/>`;
const STARS = [[264, 12], [276, 6], [288, 20], [312, 6], [322, 16], [386, 8], [398, 26], [426, 6], [430, 24], [494, 6], [508, 16]].map(([x, y], i) => `<circle class="star s${i % 2}" cx="${x}" cy="${y}" r=".6" fill="#ffffff"/>`).join("");
const MOON = '<circle cx="300" cy="11" r="5" fill="#f1ecd2"/><circle cx="298.4" cy="9.7" r="1.2" fill="#cfc8a6"/><circle cx="301.7" cy="12.7" r="1.5" fill="#cfc8a6"/>';
const LIGHTS = `<rect x="268" y="57" width="8" height="10" rx=".4" fill="#ffd27a"/>${line("M272 57v10M268 62h8", "#8a5a24", 0.6)}<rect x="286.1" y="61.6" width="6.3" height="6" rx=".4" fill="#ffd98a"/>`;
const RAIN = `<g class="rain">${line(Array.from({ length: 34 }, (_, i) => `M${262 + ((i * 47) % 250)} ${14 + ((i * 29) % 46)}l-2.4 7`).join(""), "#ffffff", 0.7, ' opacity=".55"')}</g>`;
const BOLT = '<g class="bolt"><path d="M322 25L311 45H320L313 62L333 39H323L329 25Z" fill="#ffd34d" stroke="#ffffff" stroke-width="1"/></g>';
const NO_NET = `<circle cx="276" cy="20" r="8" fill="#e53935" stroke="#ffffff" stroke-width="1.6"/>${line("M274.2 18.7q1.8-1.3 3.6 0M272.4 17.9q3.6-2.7 7.2 0", "#ffffff", 1.2)}<circle cx="276" cy="22.8" r="1" fill="#ffffff"/>${line("M271.5 25L280.5 15.5", "#ffffff", 1.5)}`;
const waves = (colour) => [15, 21].map((k, i) => line(`M${350 - k} ${(11 - k * 0.55).toFixed(1)}Q${344.5 - k} 11 ${350 - k} ${(11 + k * 0.55).toFixed(1)}M${350 + k} ${(11 - k * 0.55).toFixed(1)}Q${355.5 + k} 11 ${350 + k} ${(11 + k * 0.55).toFixed(1)}`, colour, 2.3, ` class="wave w${i}"`)).join("");
const BUBBLE = "M-15-10H15Q19-10 19-6V5Q19 9 15 9H-3L-11 16V9H-15Q-19 9-19 5V-6Q-19-10-15-10Z";
const bubble = (x, y, turn, colour, edge, ink, lines, cls) => `<g class="say ${cls}"><g transform="translate(${x} ${y}) rotate(${turn}) scale(.72)"><path d="${BUBBLE}" fill="${colour}" stroke="${edge}" stroke-width=".7"/>${lines.map((w, i) => `<rect x="-13" y="${-5 + 4.5 * i}" width="${w}" height="2.2" rx="1.1" fill="${ink}"/>`).join("")}</g></g>`;

// `state`: "backup" (the Internet is down) or "ok".
export const sceneSvg = (state, night) => {
  const down = state === "backup";
  const sky = down ? RAIN : night ? STARS + MOON : SUN;
  const body = `${sky}${night ? LIGHTS : ""}<circle class="lamp" cx="350" cy="4" r="1.9" fill="#ff4b3e"/>${waves(night ? "#8accff" : "#1e88e5")}${bubble(408, 41, -5, "#ffffff", "#aebac6", "#8b98a4", [24, 18], "s0")}${bubble(406, 17, 5, "#4caf50", "#388e3c", "#e5f6e8", [20, 25], "s1")}${down ? BOLT + NO_NET : ""}`;
  return `<svg class="scene" viewBox="0 0 ${SCENE_W} 80" aria-hidden="true" focusable="false"><g ${PEN}>${body}</g></svg>`;
};
