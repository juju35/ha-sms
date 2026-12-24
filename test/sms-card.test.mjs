import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { mockHass, NOW } from "../scripts/screenshots/mock.mjs";
import { load } from "./load.mjs";

const mc = load(["store", "releaseSubscription", "STRINGS", "ICONS", "sceneSvg", "sceneStyle", "SmsCard", "SmsMiniCard", "SmsMiniCardEditor"]);
beforeEach(() => {
  Object.assign(mc.store, { modems: null, unsubscribe: null, pending: false, retry: null });
  mc.store.cards.clear();
});
const plain = (x) => JSON.parse(JSON.stringify(x));
const settle = () => new Promise((r) => setImmediate(r));
const text = (html) => html.replace(/<style>[\s\S]*?<\/style>/g, "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
const card = async (Cls, { config = {}, ...opts } = {}) => {
  const el = new Cls();
  el._now = () => NOW;
  el._config = { type: "custom:x", ...config };
  el._hass = mockHass(opts);
  el._update = () => {};
  mc.store.cards.add(el);
  el._loadData();
  await settle();
  return el;
};
const render = (el) => {
  el._collect();
  return el._render();
};
const click = async (el, action, arg = "") => {
  render(el);
  el._click({ composedPath: () => [{ dataset: { action, arg } }], detail: 1 });
  await settle();
};
const has = (said, all) => {
  for (const s of all) assert.ok(said.includes(s), `${s} in ${said}`);
};

test("one subscription for the cards of a page, dropped with the last one", async () => {
  const a = await card(mc.SmsCard);
  const b = await card(mc.SmsMiniCard);
  assert.equal(a._hass.calls.length + b._hass.calls.length, 1);
  mc.store.cards.delete(a);
  mc.releaseSubscription();
  mc.store.cards.delete(b);
  mc.releaseSubscription();
  assert.equal(a._hass.calls.at(-1).type, "unsubscribed");
});

test("a conversation: the messages of a person and what became of them", async () => {
  const el = await card(mc.SmsCard);
  const said = text(render(el));
  has(said, ["Ready", "4G, good signal", "Numbers allowed: 1", "18 of 100 SMS", "Alex", "Sam", "Refused 1", "STATUS 09:43 · command", "Valve open. No leak any more. 09:58 · delivered", "Send"]);
  assert.doesNotMatch(said, /parcel/);
  await click(el, "person", "sam");
  assert.doesNotMatch(text(render(el)), /STATUS/);
  await click(el, "person", "refused");
  const refused = render(el);
  has(text(refused), ["Your parcel is waiting", "•• 9015 · Monday 23:12"]);
  assert.doesNotMatch(refused, /data-field="text"/);
});

test("a message is sent to the person shown, and stays written when it does not go", async () => {
  const el = await card(mc.SmsCard);
  assert.match(render(el), /data-action="send"[^>]* disabled/);
  el._input({ target: { dataset: { field: "text" }, value: " Hello " } });
  assert.doesNotMatch(render(el), /data-action="send"[^>]* disabled/);
  await click(el, "send");
  assert.deepEqual(plain(el._hass.calls.at(-1)), { modem: "home", type: "sms/send", contact: "alex", text: "Hello" });
  assert.equal(el._draft, "");
  const sad = await card(mc.SmsCard, { fail: true });
  sad._input({ target: { dataset: { field: "text" }, value: "Hello" } });
  await click(sad, "send");
  assert.equal(sad._draft, "Hello");
  assert.match(text(render(sad)), /could not send/);
});

test("what is written stays for the person it was written to", async () => {
  const el = await card(mc.SmsCard);
  render(el);
  const first = el._shownPerson;
  const other = first === "alex" ? "sam" : "alex";
  el._input({ target: { dataset: { field: "text" }, value: "Hello" } });
  // The other one writes meanwhile.
  mc.store.modems[0].messages.push({ id: "new", way: "in", kind: "text", contact: other, text: "Hi", state: "received", at: new Date(NOW).toISOString() });
  render(el);
  assert.equal(el._shownPerson, first);
  await click(el, "person", first);
  assert.equal(el._draft, "Hello");
  await click(el, "person", other);
  assert.equal(el._draft, "");
});

test("the commands, the contacts, the number refused, the test", async () => {
  const el = await card(mc.SmsCard);
  await click(el, "tab", "commands");
  has(text(render(el)), ["State of the home 09:43, by Alex STATUS", "Disarm the alarm never used · asks for a code DISARM", "•• 4107 · alerts and commands", "•• 8823 · alerts", "Unknown numbers refused: 1", "Last test arrived: Monday 09:04"]);
  await click(el, "test");
  assert.deepEqual(plain(el._hass.calls.at(-1)), { modem: "home", type: "sms/test" });
  const without = await card(mc.SmsCard, { config: { show_commands: false } });
  assert.doesNotMatch(text(render(without)), /Commands/);
});

test("the Internet is down: the alerts that went out, once each", async () => {
  const down = await card(mc.SmsCard, { state: "backup" });
  const said = text(render(down));
  has(said, ["Internet down", "By SMS since 09:02", "The Internet is down Alerts go out by SMS 3 sent", "−83 dBm", "18 SMS this month", "Leak under the kitchen sink. The water is off. Alex, Sam · 09:05 delivered", "Power cut in the garage Alex · 09:03"]);
  assert.equal(down._level(), "warn");
  await click(down, "tab", "messages");
  assert.match(render(down), /class="talk"/);
});

test("no modem, nobody yet, a modem that is silent", async () => {
  assert.match(text(render(await card(mc.SmsCard, { state: "none" }))), /No modem found/);
  mc.store.unsubscribe = null;
  assert.match(text(render(await card(mc.SmsCard, { state: "new" }))), /No contact yet/);
  mc.store.unsubscribe = null;
  const off = await card(mc.SmsCard, { state: "off" });
  has(text(render(off)), ["Modem silent", "is it plugged in"]);
  assert.equal(off._level(), "alert");
});

test("the mini card: the last message, or the last alert", async () => {
  assert.match(text(render(await card(mc.SmsMiniCard))), /Valve open\. No leak any more\. Alex, 09:58/);
  mc.store.unsubscribe = null;
  assert.match(text(render(await card(mc.SmsMiniCard, { state: "backup" }))), /Leak under the kitchen sink\. The water is off\. Sam, 09:05/);
});

test("what comes by SMS is escaped", async () => {
  const el = await card(mc.SmsCard);
  const evil = "<img src=x onerror=alert(1)>";
  const [m] = mc.store.modems;
  for (const x of m.messages) x.text = evil;
  m.messages[0].sender = evil;
  m.contacts[0].name = evil;
  m.commands[0].name = evil;
  for (const [tab, person] of [["messages", "alex"], ["messages", "refused"], ["commands", null]]) {
    el._tab = tab;
    el._person = person;
    assert.doesNotMatch(render(el), /<img/);
  }
});

test("the scene: two states by day and by night, no id, no text", () => {
  const all = ["backup", "ok"].flatMap((s) => [mc.sceneSvg(s, false), mc.sceneSvg(s, true)]);
  assert.equal(new Set(all).size, 4);
  for (const s of all) assert.doesNotMatch(s, / id="|NaN|undefined|<text/);
  assert.notEqual(mc.sceneStyle("ok", false), mc.sceneStyle("backup", false));
  for (const state of ["backup", "ok"])
    for (const night of [false, true]) {
      const images = [...mc.sceneStyle(state, night).matchAll(/url\("data:image\/svg\+xml,([^"]+)"\)/g)].map((m) => decodeURIComponent(m[1]));
      assert.equal(images.length, 3);
      for (const svg of images) {
        assert.doesNotMatch(svg, /undefined|\[object/);
        const ids = new Set([...svg.matchAll(/ id='(\w+)'/g)].map((m) => m[1]));
        for (const [, id] of svg.matchAll(/url\(#(\w+)\)/g)) assert.ok(ids.has(id), id);
      }
    }
});

test("every language has every text, with the same placeholders", () => {
  const en = mc.STRINGS.en;
  const base = (k) => k.replace(/_(zero|one|two|few|many|other)$/, "");
  const vars = (s) => [...s.matchAll(/\{\w+\}/g)].map((m) => m[0]).sort().join();
  assert.equal(Object.keys(mc.STRINGS).length, 22);
  for (const [l, table] of Object.entries(mc.STRINGS)) {
    for (const k of Object.keys(en)) assert.ok(k in table, `${l}.${k}`);
    for (const [k, v] of Object.entries(table)) assert.equal(vars(v), vars(en[k] ?? en[`${base(k)}_other`]), `${l}.${k}`);
  }
});

test("the editor names every field", () => {
  const ed = new mc.SmsMiniCardEditor();
  ed.appendChild = () => {};
  ed._hass = mockHass();
  ed._config = { type: "custom:sms-mini-card", modem: "home" };
  ed._render();
  const fields = ed._form.schema.flatMap((x) => x.schema ?? [x]);
  for (const name of ["zoom", "modem", "show_commands"]) assert.ok(fields.some((s) => s.name === name), name);
  for (const s of fields) assert.notEqual(ed._form.computeLabel(s), s.name);
});
