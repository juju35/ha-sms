// ---------------------------------------------------------------------------
// Registration
// ---------------------------------------------------------------------------
import { pickerDefine } from "./card-picker.js";
import { SMS_CARD_VERSION } from "./core.js";
import { SmsCard } from "./full-card.js";
import { SmsMiniCard } from "./mini-card.js";
import { SmsCardEditor, SmsMiniCardEditor } from "./visual-editors.js";

export const define = (name, cls) => {
  if (!customElements.get(name)) pickerDefine(name, cls);
};
define("sms-card", SmsCard);
define("sms-mini-card", SmsMiniCard);
define("sms-card-editor", SmsCardEditor);
define("sms-mini-card-editor", SmsMiniCardEditor);

window.customCards = window.customCards || [];
for (const card of [
  {
    type: "sms-card",
    name: "SMS Card",
    description: "The text messages of the home: a conversation with each person, the commands they may send, and the alerts that go out while the Internet is down.",
  },
  {
    type: "sms-mini-card",
    name: "SMS Mini Card",
    description: "The last message, or the last alert while the Internet is down, with a detail button to the full card.",
  },
]) {
  if (!window.customCards.some((c) => c.type === card.type))
    window.customCards.push({ ...card, preview: true, documentationURL: "https://github.com/juju35/ha-sms" });
}

console.info(
  `%c SMS-CARD %c v${SMS_CARD_VERSION} `,
  "color: white; background: #2e8b46; font-weight: 700;",
  "color: #2e8b46; background: white; font-weight: 700;",
);
