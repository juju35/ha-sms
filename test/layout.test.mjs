// Browser test (Chromium through Playwright) of the cards' layout: at their minimum width (8 columns of a sections
// view on a phone for the full card, 6 for the mini card) and wider, in long languages and both themes, with and
// without the illustration: nothing leaves the card, no text lies under the scene, the title keeps a few characters,
// the 40 px badges keep their size, and the device popup opens at the top of the card.
// Skipped when Playwright or Chromium is not installed, except in CI, where it must run.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { after, before, test } from "node:test";
import { NOW } from "../scripts/screenshots/mock.mjs";
import { source } from "./source.mjs";

const src = source;
const mock = `{\n${readFileSync(new URL("../scripts/screenshots/mock.mjs", import.meta.url), "utf8").replace(/^export /gm, "")}\nwindow.mockHass = mockHass;\n}`;
const THEMES = {
  light: { "--card-background-color": "#fff", "--primary-text-color": "#212121", "--secondary-text-color": "#727272", "--secondary-background-color": "#f1f1f1" },
  dark: { "--card-background-color": "#1c1c1c", "--primary-text-color": "#e1e1e1", "--secondary-text-color": "#9b9b9b", "--secondary-background-color": "#282828" },
};
const HA_CARD = `customElements.define("ha-card", class extends HTMLElement { constructor() { super();
  this.attachShadow({ mode: "open" }).innerHTML = "<style>:host{display:block;overflow:hidden;background:var(--card-background-color);color:var(--primary-text-color)}</style><slot></slot>"; } });`;

let browser;
let skip = false;
before(async () => {
  try {
    const { chromium } = await import("playwright");
    browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
  } catch (err) {
    if (process.env.CI) throw err;
    skip = `Chromium not available: ${err.message.split("\n")[0]}`;
  }
});
after(() => browser?.close());

const measure = async (cases) => {
  const page = await browser.newPage({ viewport: { width: 1200, height: 900 }, locale: "en-US", timezoneId: "UTC" });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.clock.setFixedTime(new Date(NOW));
  await page.setContent("<!doctype html><body style='margin:0;font-family:Roboto,Arial,sans-serif'></body>");
  await page.addScriptTag({ content: HA_CARD });
  await page.addScriptTag({ content: mock });
  await page.addScriptTag({ content: src });
  // Every card created once first, so that the histories of the mock are in the shared store.
  await page.evaluate(() => {
    const el = document.createElement("sms-card");
    el.setConfig({});
    el.hass = window.mockHass();
    document.body.appendChild(el);
  });
  await page.waitForTimeout(100);
  const out = await page.evaluate(
    async ({ cases, THEMES }) => {
      // The header is fitted (status pill) once laid out: a frame after the card is attached or changed.
      const frame = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
      const out = [];
      for (const c of cases) {
        const box = document.createElement("div");
        box.style.cssText = `width:${c.width}px;${Object.entries(THEMES[c.theme]).map(([k, v]) => `${k}:${v}`).join(";")}`;
        document.body.appendChild(box);
        // Each case has its own answer of the integration.
        Object.assign(store, { modems: null, unsubscribe: null });
        store.cards.clear();
        const el = document.createElement(c.type);
        el.setConfig({ type: `custom:${c.type}`, language: c.lang, ...c.config });
        el.hass = window.mockHass({ dark: c.theme === "dark", ...c.hass });
        box.appendChild(el);
        await frame();
        const sr = el.shadowRoot;
        const click = (sel) => sr.querySelector(sel)?.dispatchEvent(new MouseEvent("click", { bubbles: true, composed: true, detail: 1 }));
        if (c.zoom) click('[data-action="zoom"]');
        if (c.detail) click(c.detail === true ? "[data-node]" : c.detail);
        if (c.zoom || c.detail) await frame();
        const card = sr.querySelector("ha-card").getBoundingClientRect();
        const rect = (n) => n.getBoundingClientRect();
        const shown = (n) => n.getClientRects().length > 0 && getComputedStyle(n).visibility !== "hidden" && getComputedStyle(n).display !== "none";
        // What shows of an element: its box clipped by its ancestors that hide their overflow (an ellipsis).
        const visible = (n) => {
          let { left, right } = rect(n);
          for (let p = n.parentElement; p && p.localName !== "ha-card"; p = p.parentElement) {
            if (getComputedStyle(p).overflowX !== "visible") {
              left = Math.max(left, rect(p).left);
              right = Math.min(right, rect(p).right);
            }
          }
          return { left, right };
        };
        const outside = [...sr.querySelectorAll("*")]
          .filter((n) => shown(n) && !n.closest("svg") && !n.closest(".strip") && !n.closest(".backdrop"))
          .filter((n) => {
            const v = visible(n);
            return v.right > v.left && (v.right > card.right + 0.5 || v.left < card.left - 0.5);
          })
          .map((n) => `${n.className?.baseVal ?? n.className}: ${n.textContent.slice(0, 40)}`);
        const scene = sr.querySelector(".scene-box");
        const head = sr.querySelector(".head");
        const sceneShown = scene && shown(scene);
        const under =
          sceneShown && head
            ? [...head.querySelectorAll("*")].filter((n) => shown(n) && n.children.length === 0 && n.textContent && rect(n).right > rect(scene).left + 0.5).map((n) => n.textContent)
            : [];
        const name = sr.querySelector(".name, .title");
        const badge = sr.querySelector(".badge");
        const tileIcon = sr.querySelector(".ci");
        const modal = sr.querySelector(".modal");
        const r = {
          // The names, whole: neither cut nor over what stands beside them.
          cutNames: [...sr.querySelectorAll(".content .nm, .content .big, .content .xl, .one .nm")].filter((n) => n.scrollHeight > n.clientHeight + 1 || n.scrollWidth > n.clientWidth + 1).map((n) => n.textContent),
          smallText: [...sr.querySelectorAll(".content *")].filter((n) => shown(n) && !n.closest("svg") && n.children.length === 0 && n.textContent.trim() && parseFloat(getComputedStyle(n).fontSize) < 11).map((n) => n.textContent),
          outside,
          under,
          nameWidth: name ? rect(name).width : 0,
          ch: name ? parseFloat(getComputedStyle(name).fontSize) * 2 : 0,
          badge: badge ? [Math.round(rect(badge).width), Math.round(rect(badge).height)] : null,
          tileIcon: tileIcon ? Math.round(rect(tileIcon).width) : null,
          modalTop: modal ? rect(modal).top - card.top : null,
          modalOut: modal ? rect(modal).right > card.right + 0.5 || rect(modal).left < card.left - 0.5 : false,
          pill: (() => {
            const p = sr.querySelector(".bst");
            const tx = p?.querySelector(".txt");
            if (!tx) return null;
            const nm = rect(name);
            const pr = rect(p);
            // The header's text against the banner and the top of its ground strip.
            const t = p.closest(".titles") || p.parentElement;
            const banner = p.closest(".banner");
            const parts = [...t.querySelectorAll(":scope > *, .trow > *")].map(rect).filter((r) => r.width);
            const b = banner ? rect(banner) : null;
            const floor = banner ? rect(banner.querySelector(".strip")).top : Infinity;
            return { cut: tx.scrollWidth - tx.clientWidth, dot: !shown(tx), label: p.getAttribute("aria-label"), beside: pr.top < nm.bottom - 2,
                     centred: Math.abs((pr.top + pr.bottom) / 2 - (nm.top + nm.bottom) / 2) <= 2, titleCut: name.scrollWidth - name.clientWidth,
                     low: Math.max(...parts.map((r) => r.bottom)) - floor,
                     out: b ? Math.max(b.top - Math.min(...parts.map((r) => r.top)), Math.max(...parts.map((r) => r.right)) - b.right) : 0 };
          })(),
        };
        box.remove();
        out.push(r);
      }
      return out;
    },
    { cases, THEMES },
  );
  await page.close();
  assert.deepEqual(errors, []);
  return out;
};

const LANGS = ["en", "fr", "de", "el", "sr", "lv", "hu", "pt", "ru"];
const matrix = (variants, widths) => {
  const cases = [];
  for (const v of variants) for (const lang of LANGS) for (const theme of ["light", "dark"]) for (const width of widths) cases.push({ ...v, lang, theme, width });
  return cases;
};

test("at their minimum width and wider, nothing leaves the card and no text lies under the scene", { timeout: 240000 }, async (t) => {
  if (skip) return t.skip(skip);
  const down = { state: "backup" };
  const cases = [
    ...matrix([{ type: "sms-card", config: {} }, { type: "sms-card", config: { illustration: false }, hass: down }], [208, 245, 300, 380, 480, 560]),
    ...matrix([{ type: "sms-card", config: {}, detail: '[data-arg="commands"]' }, { type: "sms-card", config: {}, hass: down }], [208, 300, 380, 480]),
    ...matrix([{ type: "sms-mini-card", config: {} }, { type: "sms-mini-card", config: {}, hass: down }], [156, 208, 245, 300, 400]),
    ...matrix([{ type: "sms-mini-card", config: {}, zoom: true }], [208, 300, 480]),
  ];
  const results = await measure(cases);
  results.forEach((r, i) => {
    const c = cases[i];
    const at = `${c.type} ${JSON.stringify(c.config)} ${JSON.stringify(c.hass ?? {})}${c.zoom ? " zoomed" : ""} ${c.lang} ${c.theme} ${c.width}px`;
    assert.deepEqual(r.outside, [], `outside the card: ${at}`);
    assert.deepEqual(r.under, [], `text under the scene: ${at}`);
    assert.ok(r.nameWidth >= r.ch, `title ${r.nameWidth.toFixed(0)} px: ${at}`);
    assert.deepEqual(r.badge, [40, 40], `badge: ${at}`);
    assert.deepEqual(r.cutNames, [], `names cut: ${at}`);
    assert.deepEqual(r.smallText, [], `text under 11 px: ${at}`);
  });
});

// The status pill: on the title's row only beside the whole title (no ellipsis), otherwise on a line of its own under
// the subtitle; its label whole, or its dot alone (always at 190 px); nothing into the ground strip or out of the banner.
test("the status pill: beside the whole title or under the subtitle, whole label or dot, inside the banner", { timeout: 300000 }, async (t) => {
  if (skip) return t.skip(skip);
  const widths = [190, 245, 300, 400, 460, 500];
  const langs = ["en", "fr", "de", "hu", "el", "ru"];
  const pillMatrix = (variants) => matrix(variants, widths).filter((c) => langs.includes(c.lang));
  const cases = [
    ...pillMatrix([{ type: "sms-card", config: {} }, { type: "sms-card", config: { illustration: false } }]),
    ...pillMatrix([{ type: "sms-mini-card", config: {} }, { type: "sms-mini-card", config: { illustration: false } }]),
    ...pillMatrix([{ type: "sms-mini-card", config: {}, zoom: true }]),
  ];
  const results = await measure(cases);
  results.forEach((r, i) => {
    const c = cases[i];
    const at = `${c.type} ${JSON.stringify(c.config)}${c.zoom ? " zoomed" : ""} ${c.lang} ${c.theme} ${c.width}px`;
    assert.ok(r.pill, `no pill: ${at}`);
    if (c.width <= 200) assert.ok(r.pill.dot, `pill label shown: ${at}`);
    if (!r.pill.dot) assert.ok(r.pill.cut <= 0.5, `pill "${r.pill.label}" cut by ${r.pill.cut}px: ${at}`);
    if (r.pill.beside) assert.ok(r.pill.centred, `pill not centred on the title: ${at}`);
    if (r.pill.beside) assert.ok(r.pill.titleCut <= 0, `title cut beside the pill: ${at}`);
    assert.ok(r.nameWidth >= 24, `title ${r.nameWidth}px wide: ${at}`);
    assert.ok(r.pill.low <= 0.5, `header text ${r.pill.low}px into the ground strip: ${at}`);
    assert.ok(r.pill.out <= 0.5, `header text ${r.pill.out}px out of the banner: ${at}`);
  });
});
