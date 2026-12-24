// ---------------------------------------------------------------------------
// The full card: the conversations, the commands, and the alerts sent while the Internet is down
// ---------------------------------------------------------------------------
import { IllustratedCard } from "./base-card.js";
import { ICONS } from "./core.js";
import { esc, svgIcon } from "./helpers.js";
import { ensureSubscription, releaseSubscription, store } from "./store.js";

// The messages of a conversation shown at first, then more by each press.
const SHOWN = 6;
const STEP = 20;
const ALERTS = 5;
const STATES = { sending: "na", sent: "info", delivered: "ok", failed: "alert" };

export class SmsCard extends IllustratedCard {
  constructor() {
    super();
    // The tab and the person picked, or null for the first ones; what is being written.
    this._tab = null;
    this._person = null;
    this._shown = SHOWN;
    this._draft = "";
    this._busy = false;
    this.shadowRoot.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" && !ev.isComposing && ev.target?.dataset?.field === "text") this._send();
    });
  }

  static getConfigElement() {
    return document.createElement("sms-card-editor");
  }

  getCardSize() {
    return this._isFolded() ? 3 : 10;
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    releaseSubscription();
    this._tab = null;
    this._person = null;
    this._shown = SHOWN;
    this._clearDraft();
  }

  _title() {
    return "SMS";
  }

  _signature() {
    const h = this._hass;
    return [h.language, h.locale, h.themes?.darkMode, store.rev, this._config];
  }

  _collect() {
    const { modems } = store;
    this._modem = (this._config.modem ? modems?.find((m) => m.id === this._config.modem || m.title === this._config.modem) : modems?.[0]) ?? null;
  }

  _loadData() {
    ensureSubscription(this._hass);
  }

  _emptyText() {
    if (this._modem) return null;
    return store.modems ? this._t("no_source") : "…";
  }

  _level() {
    const m = this._modem;
    if (!m.connected) return "alert";
    return m.down_since ? "warn" : "ok";
  }

  _pillText() {
    const m = this._modem;
    if (!m.connected) return this._t("no_modem");
    return this._t(m.down_since ? "net_down" : "ready");
  }

  _statsText() {
    const m = this._modem;
    if (m.down_since) return [this._t("since", { h: this._when(m.down_since) })];
    const allowed = m.contacts.filter((c) => c.commands).length;
    return [m.connected && this._signalText(), this._t("allowed", { n: this._num(allowed) })].filter(Boolean);
  }

  _scene() {
    return this._modem.down_since ? "backup" : "ok";
  }

  // 0 (no network) to 4, as phones draw it.
  _bars() {
    const { signal, network } = this._modem;
    if (signal === null || (!network && signal <= -111)) return 0;
    return signal >= -75 ? 4 : signal >= -89 ? 3 : signal >= -101 ? 2 : 1;
  }

  _signalText() {
    const n = this._bars();
    const word = this._t(n > 2 ? "sig_good" : n === 2 ? "sig_fair" : n ? "sig_low" : "sig_none");
    return [this._modem.network?.toUpperCase(), word].filter(Boolean).join(", ");
  }

  _name(id) {
    return this._modem.contacts.find((c) => c.id === id)?.name ?? "";
  }

  // The hour, with its day when it is not today.
  _when(iso) {
    const ms = Date.parse(iso);
    const day = (t) => this._date(t, { year: "numeric", month: "numeric", day: "numeric" });
    if (day(ms) === day(this._now())) return this._hour(ms);
    const near = this._now() - ms < 6 * 86400000;
    return this._date(ms, { ...(near ? { weekday: "long" } : { day: "numeric", month: "short" }), hour: "numeric", minute: "2-digit" });
  }

  _tabs() {
    const tabs = [this._modem.down_since && "backup", "messages", this._config.show_commands !== false && "commands"].filter(Boolean);
    return { tabs, tab: tabs.includes(this._tab) ? this._tab : tabs[0] };
  }

  _pillButton(action, arg, text, on, level = "info") {
    return `<button class="pill s-${level}${on ? " on" : ""}" data-action="${action}" data-arg="${esc(arg)}" aria-pressed="${on}">${esc(text)}</button>`;
  }

  _nav() {
    const { tabs, tab } = this._tabs();
    const m = this._modem;
    const n = this._bars();
    const quota = `<span class="sm quota s-${n > 2 ? "ok" : n ? "warn" : "alert"}">${svgIcon(ICONS[`s${Math.min(3, n)}`])}${esc(this._t("count", { a: this._num(m.sent), b: this._num(m.limit) }))}</span>`;
    const names = { backup: "net_down", messages: "tab_messages", commands: "tab_commands" };
    return `<div class="bar2"><div class="pills">${tabs.length > 1 ? tabs.map((t) => this._pillButton("tab", t, this._t(names[t]), t === tab)).join("") : ""}</div>${quota}</div>`;
  }

  // ── Conversations ────────────────────────────────────────────────────────

  _status(msg) {
    if (msg.way === "out") return this._t(`st_${msg.state}`);
    return msg.kind === "command" ? this._t("command") : msg.kind === "late" ? this._t("late") : "";
  }

  _messages() {
    const { contacts, messages } = this._modem;
    const refused = messages.filter((x) => x.kind === "refused");
    const people = contacts.map((c) => c.id);
    const last = messages.findLast((x) => x.contact)?.contact;
    const person = this._person === "refused" && refused.length ? "refused" : (people.find((id) => id === this._person) ?? people.find((id) => id === last) ?? people[0]);
    this._shownPerson = person;
    const list = person === "refused" ? refused : messages.filter((x) => x.contact === person);
    const pills = contacts.map((c) => this._pillButton("person", c.id, c.name, c.id === person, "ok"));
    if (refused.length) pills.push(this._pillButton("person", "refused", `${this._t("refused")} ${this._num(refused.length)}`, person === "refused", "alert"));
    const older = list.length > this._shown ? `<button class="pill older" data-action="older">${esc(this._t("older"))}</button>` : "";
    const talk = list
      .slice(-this._shown)
      .map((x) => {
        const under = [x.sender ? `•• ${x.sender}` : "", this._when(x.at), this._status(x)].filter(Boolean).join(" · ");
        return `<div class="msg ${x.way}" data-key="m${esc(x.id)}"><span class="bub">${esc(x.text)}</span><span class="sm${x.state === "failed" ? " ctx s-alert" : ""}">${esc(under)}</span></div>`;
      })
      .join("");
    const label = this._t("write_to", { name: this._name(person) });
    const write =
      person && person !== "refused"
        ? `<div class="write" data-key="write"><input type="text" data-field="text" maxlength="765" placeholder="${esc(label)}" aria-label="${esc(label)}" enterkeyhint="send" autocomplete="off"><span class="s-ok">${this._button("send", this._t("send"), { icon: ICONS.send, primary: true, attr: `data-action="send" aria-label="${esc(this._t("send"))}"${this._draft.trim() && !this._busy ? "" : " disabled"}` })}</span></div>`
        : "";
    if (!people.length) return `<div class="tile sm">${esc(this._t("no_contact"))}</div>`;
    return `<div class="pills">${pills.join("")}</div><div class="talk" data-key="talk">${older}${talk || `<span class="sm">${esc(this._t("no_message"))}</span>`}</div>${write}`;
  }

  // ── Commands ─────────────────────────────────────────────────────────────

  _commands() {
    const { commands, contacts, messages } = this._modem;
    const lines = commands.map((c) => {
      const used = c.used ? this._t("used_by", { d: this._when(c.used.at), name: this._name(c.used.contact) || "?" }) : this._t("never");
      return `<div class="ln s-${c.confirm ? "ok" : "info"}"><span class="ctx">${svgIcon(c.confirm ? ICONS.lock : ICONS.command)}</span><span class="col"><span class="nm">${esc(c.name)}</span><span class="sm">${esc([used, c.confirm && this._t("confirm")].filter(Boolean).join(" · "))}</span></span><code class="word">${esc(c.word)}</code></div>`;
    });
    const people = contacts.map((c) => {
      const may = this._t(c.commands ? (c.alerts ? "both" : "commands_only") : c.alerts ? "alerts_only" : "nothing");
      return `<div class="tile who s-${c.commands ? "ok" : "na"}"><span class="ci">${svgIcon(ICONS.person)}</span><span class="col"><span class="nm">${esc(c.name)}</span><span class="sm">•• ${esc(c.tail)} · ${esc(may)}</span></span></div>`;
    });
    const refused = messages.filter((x) => x.kind === "refused");
    const last = refused.at(-1);
    const no = last
      ? `<button class="tile who s-alert" data-action="person" data-arg="refused"><span class="ci">${svgIcon(ICONS.refused)}</span><span class="col"><span class="nm">${esc(this._t("refused_n", { n: this._num(refused.length) }))}</span><span class="sm">•• ${esc(last.sender)} · ${esc(this._when(last.at))} · ${esc(this._t("no_answer"))}</span></span></button>`
      : "";
    const asked = lines.length ? `<div class="sect sm">${esc(this._t("ask_title"))}</div><div class="tile list">${lines.join("")}</div>` : `<div class="tile sm">${esc(this._t("no_command"))}</div>`;
    return `${asked}${people.length ? `<div class="sect sm">${esc(this._t("contacts"))}</div><div class="g2">${people.join("")}</div>` : ""}${no}${this._test()}`;
  }

  _test() {
    const { contacts, last_test: last } = this._modem;
    if (!contacts.some((c) => c.alerts)) return "";
    return `<div class="row ends"><span class="sm">${esc(last ? this._t("last_test", { d: this._when(last) }) : this._t("no_test"))}</span>${this._button("test", this._t("test_btn"), { icon: ICONS.test, attr: `data-action="test"${this._busy ? " disabled" : ""}` })}</div>`;
  }

  // ── The Internet is down ─────────────────────────────────────────────────

  // The same alert to several people is one line.
  _alerts() {
    const since = Date.parse(this._modem.down_since);
    const groups = [];
    for (const x of this._modem.messages) {
      if (x.way !== "out" || !x.backup || x.kind === "reply" || Date.parse(x.at) < since) continue;
      const g = groups.at(-1);
      if (g && g.text === x.text && Date.parse(x.at) - Date.parse(g.at) < 300000) g.all.push(x);
      else groups.push({ text: x.text, at: x.at, all: [x] });
    }
    return groups.reverse();
  }

  _backup() {
    const m = this._modem;
    const alerts = this._alerts();
    const n = alerts.length;
    const worst = (g) => ["failed", "sending", "sent", "delivered"].find((s) => g.all.some((x) => x.state === s));
    const lines = alerts.slice(0, ALERTS).map((g) => {
      const state = worst(g);
      return `<div class="ln s-${STATES[state]}"><span class="ci">${svgIcon(ICONS.message)}</span><span class="col"><span class="nm clamp">${esc(g.text)}</span><span class="sm">${esc([g.all.map((x) => this._name(x.contact)).filter(Boolean).join(", "), this._when(g.at)].join(" · "))}</span></span><span class="tag">${esc(this._t(`st_${state}`))}</span></div>`;
    });
    const bars = this._bars();
    const share = Math.min(100, Math.round((m.sent / m.limit) * 100));
    return `<div class="tile hot hero s-warn"><span class="ci">${svgIcon(ICONS.noNet)}</span><span class="col"><span class="nm">${esc(this._t("down_title"))}</span><span class="sm">${esc(this._t("down_text"))}</span></span><span class="right"><span class="big ctx">${esc(this._num(n))}</span><span class="sm">${esc(this._t("sent"))}</span></span></div>
      <div class="g2"><div class="tile who s-${bars > 2 ? "ok" : bars ? "warn" : "alert"}"><span class="bars" aria-hidden="true">${[1, 2, 3, 4].map((i) => `<b${i <= bars ? ' class="on"' : ""}></b>`).join("")}</span><span class="col"><span class="nm">${esc(this._signalText())}</span><span class="sm">${m.signal === null ? "" : esc(`${this._num(m.signal)} dBm`)}</span></span></div>
      <div class="tile s-${share >= 90 ? "alert" : "info"}"><span class="nm">${esc(this._t("month", { n: this._num(m.sent) }))}</span><span class="bar"><b style="width:${share}%"></b></span><span class="sm">${esc(this._t("limit", { n: this._num(m.limit) }))}</span></div></div>
      ${lines.length ? `<div class="tile list">${lines.join("")}</div>` : ""}${this._test()}`;
  }

  _body() {
    const { tab } = this._tabs();
    const draw = { backup: () => this._backup(), messages: () => this._messages(), commands: () => this._commands() };
    const off = this._modem.connected ? "" : `<div class="note s-alert">${esc(this._t("gone"))}</div>`;
    return `${off}${this._nav()}${draw[tab]()}`;
  }

  _input(ev) {
    if (ev.target?.dataset?.field !== "text") return;
    // A message that comes in changes the person shown first: the one written to stays.
    this._person ??= this._shownPerson;
    const could = !!this._draft.trim();
    this._draft = ev.target.value;
    if (could !== !!this._draft.trim()) this._redraw();
  }

  _clearDraft() {
    this._draft = "";
    const input = this.shadowRoot.querySelector?.('[data-field="text"]');
    if (input) input.value = "";
  }

  async _ask(message) {
    this._busy = true;
    this._error = null;
    this._redraw();
    let done = true;
    try {
      await this._hass.callWS({ modem: this._modem.id, ...message });
    } catch (err) {
      this._error = err?.message || this._t("st_failed");
      done = false;
    }
    this._busy = false;
    this._redraw();
    return done;
  }

  async _send() {
    const text = this._draft.trim();
    if (!text || this._busy || !this._shownPerson) return;
    if (!(await this._ask({ type: "sms/send", contact: this._shownPerson, text }))) return;
    // Not what was written meanwhile.
    if (this._draft.trim() === text) this._clearDraft();
    this._redraw();
  }

  _action(action, arg) {
    if (action === "send") {
      this._send();
      return;
    }
    if (action === "test") {
      this._ask({ type: "sms/test" });
      return;
    }
    if (action === "tab") this._tab = arg;
    else if (action === "person") {
      this._tab = "messages";
      // What was written was for someone else.
      if (arg !== this._shownPerson) this._clearDraft();
      this._person = arg;
      this._shown = SHOWN;
    } else if (action === "older") this._shown += STEP;
    this._redraw();
  }
}
