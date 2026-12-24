// ---------------------------------------------------------------------------
// The mini card: the header, and the last message; its detail button unfolds the full card
// ---------------------------------------------------------------------------
import { SmsCard } from "./full-card.js";
import { esc } from "./helpers.js";

export class SmsMiniCard extends SmsCard {
  static get mini() {
    return true;
  }

  static getConfigElement() {
    return document.createElement("sms-mini-card-editor");
  }

  // The last alert while the Internet is down, else the last message.
  _miniLine() {
    const m = this._modem;
    if (!m.connected) return "";
    const last = m.messages.findLast((x) => (m.down_since ? x.backup && x.way === "out" : x.kind !== "refused"));
    if (!last) return "";
    const level = m.down_since ? "warn" : "na";
    return `<div class="row one ends s-${level}"><span class="nm clamp">${esc(last.text)}</span><span class="sm${m.down_since ? " ctx" : ""}">${esc([this._name(last.contact), this._when(last.at)].filter(Boolean).join(", "))}</span></div>`;
  }
}
