// Every capture of screenshots/: the stills (stills.mjs) and the GIFs (animations.mjs), each with its dark twin. The
// screenshots test reads it to flag a file of screenshots/ that no script produces any more.
// A light shot and its dark twin, both in English.
const pair = (file, extra = {}) => [
  { file, theme: "light", ...extra },
  { file: `${file}-dark`, theme: "dark", ...extra },
];

export const FULL = 480;
export const MINI = 400;
const DOWN = { state: "backup" };
export const SHOTS = [
  // A conversation: an alert, two commands and their answers.
  ...pair("card", { tag: "sms-card", config: {} }),
  // The Internet is down: the alerts go out by SMS.
  ...pair("card-backup", { tag: "sms-card", config: {}, hass: DOWN }),
  // What can be asked, and by whom.
  ...pair("card-commands", { tag: "sms-card", config: {}, clicks: ['[data-arg="commands"]'] }),
  // Without the illustration.
  ...pair("card-classic", { tag: "sms-card", config: { illustration: false } }),
  // The mini card: the last message, the last alert, and unfolded by its detail button.
  ...pair("mini-card", { tag: "sms-mini-card", config: {}, width: MINI }),
  ...pair("mini-card-backup", { tag: "sms-mini-card", config: {}, hass: DOWN, width: MINI }),
  ...pair("mini-card-zoom", { tag: "sms-mini-card", config: {}, clicks: ['[data-action="zoom"]'] }),
];

export const GIFS = [
  // All is well.
  { name: "banner", tag: "sms-card", width: 480, banner: true, config: {} },
  // The Internet is down: a storm.
  { name: "banner-backup", tag: "sms-card", width: 480, banner: true, config: {}, hass: DOWN },
];
