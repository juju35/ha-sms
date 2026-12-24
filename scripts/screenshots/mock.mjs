// A mock SMS integration for the screenshots and the tests: invented people and messages, on a fixed clock (NOW).
export const NOW = Date.parse("2026-06-23T10:04:00+02:00");
const MIN = 60000;
const ago = (min) => new Date(NOW - min * MIN).toISOString();
let serial = 0;
const msg = (way, kind, contact, min, text, state = way === "out" ? "delivered" : "received", more = {}) => ({ id: `m${serial++}`, way, kind, contact, text, state, at: ago(min), backup: false, ...more });

const talk = () => [
  msg("in", "refused", null, 652, "Your parcel is waiting, open the link", "received", { sender: "9015" }),
  msg("out", "alert", "sam", 23, "Leak under the kitchen sink. The water is off."),
  msg("out", "alert", "alex", 23, "Leak under the kitchen sink. The water is off."),
  msg("in", "command", "alex", 21, "STATUS"),
  msg("out", "reply", "alex", 21, "Alarm on. 19.4 °C in the living room. Water off. All is closed."),
  msg("in", "command", "alex", 6, "WATER OPEN"),
  msg("out", "reply", "alex", 6, "Valve open. No leak any more."),
];
const outage = () =>
  [["The Internet is down", 62, ["alex", "sam"]], ["Power cut in the garage", 61, ["alex"]], ["Leak under the kitchen sink. The water is off.", 59, ["alex", "sam"]]].flatMap(([text, min, people]) =>
    people.map((who) => msg("out", "alert", who, min, text, "delivered", { backup: true })),
  );

// `state`: "ok", "backup" (the Internet is down), "off" (no modem), "new" (nobody, nothing yet), "none" (no modem for
// this user) or "loading"; `fail`: what is sent does not go.
export const mockHass = ({ dark = false, state = "ok", calls = [], fail = false } = {}) => {
  serial = 0;
  const empty = state === "new";
  const down = state === "backup";
  const modem = {
    id: "home", title: "SMS", connected: state !== "off", signal: -83, network: "4g", operator: "Example Mobile", sent: empty ? 0 : 18, limit: 100, internet: true,
    down_since: down ? ago(62) : null, last_test: empty ? null : ago(1500),
    contacts: empty ? [] : [{ id: "alex", name: "Alex", tail: "4107", alerts: true, commands: true }, { id: "sam", name: "Sam", tail: "8823", alerts: true, commands: false }],
    commands: empty
      ? []
      : [
          { id: "status", name: "State of the home", word: "STATUS", confirm: false, action: null, used: { at: ago(21), contact: "alex" } },
          { id: "heating", name: "Set the heating", word: "HEATING", confirm: false, action: "script.heating", used: { at: ago(2900), contact: "alex" } },
          { id: "alarm", name: "Disarm the alarm", word: "DISARM", confirm: true, action: "script.disarm", used: null },
          { id: "water", name: "Open the water", word: "WATER OPEN", confirm: true, action: "script.water", used: { at: ago(6), contact: "alex" } },
        ],
    messages: empty ? [] : down ? outage() : talk(),
  };
  return {
    language: "en",
    locale: { language: "en", number_format: "language", time_format: "24" },
    themes: { darkMode: dark },
    user: { is_admin: true, name: "Admin" },
    config: { components: ["sms"], time_zone: "Europe/Paris" },
    states: {},
    calls,
    connection: {
      subscribeMessage: async (callback, message) => {
        calls.push(message);
        if (state !== "loading") callback({ modems: state === "none" ? [] : [modem] });
        return () => calls.push({ type: "unsubscribed" });
      },
    },
    callWS: async (message) => {
      calls.push(message);
      if (fail) throw { code: "not_sent", message: "The modem could not send the message." };
      return null;
    },
  };
};
