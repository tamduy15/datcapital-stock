export const STOCK_LOADING_KEY = "datcapital_loading_symbol";

export function setStockLoadingSymbol(symbol: string) {
  if (typeof window === "undefined") return;
  sessionStorage.setItem(STOCK_LOADING_KEY, String(symbol || "").toUpperCase());
}

export function getStockLoadingSymbol() {
  if (typeof window === "undefined") return null;
  return sessionStorage.getItem(STOCK_LOADING_KEY);
}

export function clearStockLoadingSymbol() {
  if (typeof window === "undefined") return;
  sessionStorage.removeItem(STOCK_LOADING_KEY);
}