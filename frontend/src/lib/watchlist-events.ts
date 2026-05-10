export const WATCHLIST_CHANGED_EVENT = "watchlist-changed";

export function emitWatchlistChanged() {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent(WATCHLIST_CHANGED_EVENT));
}