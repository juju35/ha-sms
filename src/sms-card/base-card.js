// ---------------------------------------------------------------------------
// What the full card and the mini card share: their life on the page, the illustrated header, the folding of the mini
// card and the popups. The card itself (what it reads, what it says) is in full-card.js.
// ---------------------------------------------------------------------------
import { ICONS } from "./core.js";
import { esc, fmtLang, navigate, plural, svgIcon, t } from "./helpers.js";
import { sceneStyle, sceneSvg } from "./scene.js";
import { inDialog, morph, watchOutside } from "./shadow-dom-patching.js";
import { store } from "./store.js";
import { BANNER_STYLE, BASE_STYLE, CARD_STYLE, COMMON_STYLE, textWidth } from "./styles.js";

export class IllustratedCard extends HTMLElement {
  // The mini card shows its header and a line until its detail button unfolds it.
  static get mini() {
    return false;
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._html = "";
    this._zoomed = false;
    // The popup, or null; the section unfolded by the user, or null; what Home Assistant refused.
    this._detail = null;
    this._open = null;
    this._error = null;
    this.shadowRoot.addEventListener("click", (ev) => this._click(ev));
    this.shadowRoot.addEventListener("input", (ev) => this._input?.(ev));
    this._onKey = (ev) => {
      if (this._detail && ev.key === "Escape") {
        ev.stopPropagation();
        this._closeDetail(true);
      }
    };
    // A click elsewhere on the page closes the popup, and only that; without a popup it folds back what was unfolded.
    this._onOutside = (ev) => {
      if (inDialog(ev)) return;
      if (this._detail) this._closeDetail(false);
      else if (this._zoomed) this._setZoom(false);
      else if (this._open !== null) {
        this._open = null;
        this._redraw();
      }
    };
  }

  static getStubConfig() {
    return {};
  }

  // 8 columns: 208 px on a phone; the folded mini card fits in 6.
  getGridOptions() {
    return this._isFolded() ? { columns: 6, min_columns: 6 } : { columns: 12, min_columns: 8 };
  }

  setConfig(config) {
    if (!config) throw new Error("Invalid configuration");
    this._config = { ...config };
    // show_title / show_subtitle: the header's title and its stats line, hidden by the stylesheet (the pill stays).
    this.toggleAttribute?.("hide-title", config.show_title === false);
    this.toggleAttribute?.("hide-subtitle", config.show_subtitle === false);
    this._html = "";
    this._update();
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._config) return;
    const sig = this._signature();
    if (this._sig && sig.length === this._sig.length && sig.every((v, i) => v === this._sig[i])) return;
    this._update(sig);
  }

  get hass() {
    return this._hass;
  }

  connectedCallback() {
    store.cards.add(this);
    (this._outsideWatch ??= watchOutside(this, (ev) => this._onOutside(ev))).on();
    // The durations follow the clock: checked every minute.
    clearInterval(this._timer);
    this._timer = setInterval(() => this._hass && this._config && (this.hass = this._hass), 60000);
    if (!this._fitObserver && typeof ResizeObserver === "function") this._fitObserver = new ResizeObserver(() => this._fitPill());
    this._fitObserver?.observe(this);
    // The histories are asked for once the card is on screen.
    if (!this._seen && typeof IntersectionObserver === "function") {
      this._seenObserver ??= new IntersectionObserver((entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        this._seen = true;
        this._seenObserver.disconnect();
        this._loadData();
      });
      this._seenObserver.observe(this);
    }
    document.fonts?.ready?.then(() => this._fitPill());
    this._update();
  }

  disconnectedCallback() {
    store.cards.delete(this);
    this._outsideWatch?.off();
    this._fitObserver?.disconnect();
    this._seenObserver?.disconnect();
    clearInterval(this._timer);
    // Left (another view, a conditional card hidden): the popup closes without anything else, everything folds back.
    this._detail = null;
    this._open = null;
    this._zoomed = false;
    window.removeEventListener("keydown", this._onKey);
  }

  // Data asked for has arrived: drawn again.
  _dataChanged() {
    if (this._hass && this._config) this._update();
  }

  _t(key, vars) {
    return t(this._hass, this._config, key, vars);
  }

  _p(key, n) {
    return plural(this._hass, this._config, key, n, this._num(n));
  }

  _loc() {
    return fmtLang(this._hass, this._config);
  }

  _num(n, options = {}) {
    try {
      return new Intl.NumberFormat(this._loc(), options).format(n).replace(/^-/, "−");
    } catch (_e) {
      return String(n);
    }
  }

  _pct(x) {
    return this._num(x, { style: "percent", maximumFractionDigits: 0 });
  }

  // A date or a time in the language, the time zone and the clock (12 or 24 h) of Home Assistant.
  _date(ms, options) {
    const f = this._hass.locale?.time_format;
    const tz = this._hass.locale?.time_zone === "local" ? null : this._hass.config?.time_zone;
    const clock = options.hour ? (f === "12" ? { hour12: true } : f === "24" ? { hourCycle: "h23" } : {}) : {};
    try {
      return new Intl.DateTimeFormat(this._loc(), { ...options, ...clock, ...(tz ? { timeZone: tz } : {}) }).format(new Date(ms));
    } catch (_e) {
      return "";
    }
  }

  _hour(ms) {
    return this._date(ms, { hour: "numeric", minute: "2-digit" });
  }

  _now() {
    return Date.now();
  }

  _update(sig) {
    if (!this._hass || !this._config) return;
    this._sig = sig ?? this._signature();
    this._collect();
    if (this.isConnected) this._loadData();
    const html = this._render();
    if (html !== this._html) {
      this._html = html;
      morph(this.shadowRoot, html);
    }
    this._fitPill();
  }

  // Drawn again after an action of the user, the states unchanged.
  _redraw() {
    this._update(this._sig);
  }

  _onScreen() {
    return this._seen || typeof IntersectionObserver !== "function";
  }

  _isFolded() {
    return this.constructor.mini && !this._zoomed;
  }

  // Night: forced by illustration_theme, else Home Assistant's dark theme alone (a light theme keeps the day banner
  // after sunset).
  _night() {
    const mode = this._config.illustration_theme;
    if (mode === "night") return true;
    if (mode === "day") return false;
    return !!this._hass?.themes?.darkMode;
  }

  _icon(icon) {
    return icon.mdi ? `<ha-icon icon="${esc(icon.mdi)}"></ha-icon>` : svgIcon(icon.path ?? icon);
  }

  _pill() {
    const text = this._pillText();
    return `<span class="bst s-${this._level()}" role="img" title="${esc(text)}" aria-label="${esc(text)}"><span class="dot"></span><span class="txt">${esc(text)}</span></span>`;
  }

  // A pill on a line of its own leaves it for a moment to be measured: the card keeps the height it had before the
  // drawing meanwhile, or a page scrolled to its end would move up.
  _fitPill() {
    const { style } = this;
    if (style) style.minHeight = `${this._fitHeight || 0}px`;
    this._measurePill();
    if (!style) return;
    style.minHeight = "";
    this._fitHeight = this.offsetHeight;
  }

  // The banner's status pill, measured after each render and on a new width (in every language): it sits on the
  // title's row, right after the title, only when the whole title and the pill's whole label fit there; otherwise it
  // takes a line of its own under the subtitle (.below), the title whole on its row (cut only when it does not fit
  // alone) and the subtitle on one line. When the three lines do not fit in the banner above the ground strip, or
  // the label does not fit its line, the pill shows its dot alone (.dot-only): beside the title when the whole title
  // leaves it room, else under the subtitle.
  _measurePill() {
    for (const t of this.shadowRoot?.querySelectorAll?.(".head .titles, .header .titles, .mhead") || []) {
      const row = t.matches(".mhead") ? t : t.querySelector(".trow");
      const chips = row ? [...row.querySelectorAll(":scope > .bst")] : [];
      if (!chips[0]?.getBoundingClientRect) continue;
      t.classList.remove("below", "dot-only");
      const name = row.querySelector(".name, .title");
      const gap = parseFloat(getComputedStyle(row).columnGap) || 0;
      const outer = (c) => c.getBoundingClientRect().width + (parseFloat(getComputedStyle(c).marginLeft) || 0) + (parseFloat(getComputedStyle(c).marginRight) || 0);
      const others = [...row.children].filter((c) => c !== name && !chips.includes(c) && c.getClientRects().length);
      const room = row.getBoundingClientRect().width - others.reduce((w, c) => w + outer(c) + gap, 0);
      const title = name && getComputedStyle(name).display !== "none" ? textWidth(name) + gap : 0;
      const pills = () => chips.reduce((w, c) => w + c.getBoundingClientRect().width, gap * (chips.length - 1));
      if (title + pills() <= room) continue;
      t.classList.add("below");
      const banner = t.closest(".banner") || t;
      const ground = banner.querySelector(".strip");
      const floor = ground ? ground.getBoundingClientRect().top : banner.getBoundingClientRect().bottom;
      const box = t.getBoundingClientRect();
      const whole = chips.every((c) => {
        const tx = c.querySelector(".txt");
        return !tx || tx.scrollWidth <= tx.clientWidth + 0.5;
      });
      if (whole && box.bottom <= floor + 0.5 && box.top >= banner.getBoundingClientRect().top - 0.5) continue;
      t.classList.add("dot-only");
      if (title + pills() <= room) t.classList.remove("below");
    }
  }

  _titleBlock() {
    const stats = this._statsText();
    return `<div class="badge s-${this._level()}">${svgIcon(ICONS.badge)}</div>
      <div class="titles">
        <div class="trow"><div class="name">${esc(this._config.title || this._title())}</div>${this._pill()}</div>
        <div class="stats" title="${esc(stats.join(" · "))}">${stats.map((s) => `<span>${esc(s)}</span>`).join("")}</div>
      </div>`;
  }

  _header() {
    const buttons = this._headButtons() + this._zoomButton();
    const n = (buttons.match(/<button/g) || []).length;
    const tools = n ? `<div class="tools t${n}">${buttons}</div>` : "";
    if (this._config.illustration === false) return `<div class="header">${this._titleBlock()}${tools}</div>`;
    const night = this._night();
    return `<div class="banner${night ? " night" : ""}">
      <div class="scene-box ${this._scene()}"><div class="scene-art"></div>${sceneSvg(this._scene(), night, this._sceneInfo())}</div>
      <div class="strip"></div>
      <div class="head">${this._titleBlock()}</div>${tools}
    </div>`;
  }

  // What the scene tells beside its state.
  _sceneInfo() {
    return {};
  }

  // The round buttons of the header, at its top right corner.
  _headButtons() {
    return "";
  }

  _tool(action, icon, label, extra = "") {
    return `<button class="tool" data-action="${action}" title="${esc(label)}" aria-label="${esc(label)}"${extra}>${svgIcon(icon)}</button>`;
  }

  _zoomButton() {
    if (!this.constructor.mini || this._config.zoom === false) return "";
    const z = this._zoomed;
    return this._tool("zoom", z ? ICONS.collapse : ICONS.expand, this._t(z ? "zoom_out" : "zoom_in"), ` aria-expanded="${z}"`);
  }

  _setZoom(zoomed) {
    this._zoomed = zoomed;
    if (!zoomed) {
      this._detail = null;
      this._open = null;
      window.removeEventListener("keydown", this._onKey);
    }
    this._redraw();
  }

  _render() {
    const empty = this._emptyText();
    const art = empty || this._config.illustration === false ? "" : `${sceneStyle(this._scene(), this._night())}\n`;
    const styles = `<style>${COMMON_STYLE}${BANNER_STYLE}${art}${BASE_STYLE}${CARD_STYLE}</style>`;
    if (empty) return `${styles}<ha-card><div class="warning">${esc(empty)}</div></ha-card>`;
    const popup = this._detail ? this._detailHtml() : "";
    const body = this._isFolded() ? this._miniLine() : `<div class="content">${this._errorNote()}${this._body()}</div>`;
    return `${styles}<ha-card class="${this._isFolded() ? "folded" : ""}${popup ? " pop" : ""}">
        ${this._header()}
        ${body}
        ${popup}
      </ha-card>`;
  }

  _errorNote() {
    return this._error ? `<div class="note s-alert" role="alert">${esc(this._error)}</div>` : "";
  }

  _button(action, text, { icon = "", primary = false, cls = "", attr = "" } = {}) {
    return `<button class="btn${primary ? " primary" : ""}${cls ? ` ${cls}` : ""}" ${attr || `data-action="${action}"`}>${icon ? svgIcon(icon) : ""}<span>${esc(text)}</span></button>`;
  }

  // A foldable section: its title, what it holds in short, a chevron pointing right when folded.
  _fold(key, title, summary, body) {
    const open = this._open === key;
    return `<div class="fold" data-key="fold-${key}"><button class="foldhd" data-action="fold" data-arg="${key}" aria-expanded="${open}"><span class="nm">${esc(title)}</span><span class="sm">${esc(summary)}</span>${svgIcon(ICONS.chevron)}</button>${open ? body : ""}</div>`;
  }

  _dialog(level, head, body, actions) {
    const close = esc(this._t("close"));
    return `<div class="backdrop" data-action="backdrop">
      <div class="modal s-${level}" role="dialog" aria-modal="true" aria-labelledby="dlg-title">
        <div class="mhead">${head}<button class="close" data-action="close" title="${close}" aria-label="${close}">${svgIcon(ICONS.close)}</button></div>
        ${this._errorNote()}${body}
        <div class="actions">${actions}</div>
      </div>
    </div>`;
  }

  // Opens a popup; from the keyboard (no click count), the focus goes to its close button.
  _openDetail(detail, keyboard = false) {
    this._detail = detail;
    this._error = null;
    window.addEventListener("keydown", this._onKey);
    this._redraw();
    if (keyboard) this.shadowRoot.querySelector?.(".modal .close")?.focus({ preventScroll: true });
  }

  _closeDetail(refocus) {
    if (!this._detail) return;
    const opener = this._opener;
    this._detail = null;
    this._opener = null;
    window.removeEventListener("keydown", this._onKey);
    this._redraw();
    if (refocus && opener?.isConnected) opener.focus?.({ preventScroll: true });
  }

  // Calls an action; what Home Assistant refuses is told in the card.
  async _call(domain, service, data) {
    this._error = null;
    try {
      await this._hass.callService(domain, service, data);
      return true;
    } catch (err) {
      this._error = this._t("failed", { msg: err?.message || String(err) });
      this._redraw();
      return false;
    }
  }

  _click(ev) {
    const path = ev.composedPath();
    const nav = path.find((n) => n.dataset?.nav);
    if (nav) {
      this._closeDetail(false);
      navigate(nav.dataset.nav);
      return;
    }
    const node = path.find((n) => n.dataset?.action);
    const { action, arg } = node?.dataset ?? {};
    if (!action) return;
    // In a popup, its close button and the backdrop itself close it.
    if (action === "backdrop") {
      if (path[0] === node) this._closeDetail(true);
      return;
    }
    if (action === "close") this._closeDetail(true);
    else if (action === "zoom") {
      this._setZoom(!this._zoomed);
      if (ev.detail === 0) this.shadowRoot.querySelector?.('[data-action="zoom"]')?.focus({ preventScroll: true });
    } else if (action === "fold") {
      this._open = this._open === arg ? null : arg;
      this._redraw();
    } else {
      if (!this._detail) this._opener = node;
      this._action(action, arg, ev);
    }
  }
}
