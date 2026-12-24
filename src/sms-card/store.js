// ---------------------------------------------------------------------------
// The modems, one subscription for all the cards of a page
// ---------------------------------------------------------------------------

export const store = {
  cards: new Set(),
  rev: 0,
  // null until the integration answered; an empty list when there is none, or none for this user.
  modems: null,
  unsubscribe: null,
  pending: false,
  retry: null,
};

export const storeChanged = () => {
  store.rev++;
  for (const card of store.cards) card._dataChanged();
};

// Home Assistant subscribes again by itself after a reconnection.
export const ensureSubscription = async (hass) => {
  if (store.unsubscribe || store.pending || store.retry || !hass?.connection) return;
  store.pending = true;
  try {
    store.unsubscribe = await hass.connection.subscribeMessage(
      (event) => {
        store.modems = event.modems;
        storeChanged();
      },
      { type: "sms/subscribe" },
    );
  } catch (_e) {
    // The integration is not there, or not yet: asked again in a minute.
    store.modems ??= [];
    store.retry = setTimeout(() => {
      store.retry = null;
      for (const card of store.cards) card._dataChanged();
    }, 60000);
    storeChanged();
  }
  store.pending = false;
};

export const releaseSubscription = () => {
  if (store.cards.size || !store.unsubscribe) return;
  store.unsubscribe();
  store.unsubscribe = null;
};
