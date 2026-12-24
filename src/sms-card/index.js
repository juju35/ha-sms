// Entry point: the card's modules in their original order. scripts/build-frontend.mjs assembles them in this order into
// the single classic script the integration serves.
import "./card-picker.js";
import "./i18n/strings.js";
import "./core.js";
import "./helpers.js";
import "./store.js";
import "./shadow-dom-patching.js";
import "./scene-art.js";
import "./scene.js";
import "./styles.js";
import "./base-card.js";
import "./full-card.js";
import "./mini-card.js";
import "./visual-editors.js";
import "./register.js";
