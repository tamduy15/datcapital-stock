import { getAccessToken } from "@/lib/auth-storage";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "https://api.datcap.com.vn/api/v1";

export type WatchlistStatusResponse = {
  user_id: string;
  symbol: string;
  in_watchlist: boolean;
};

export type WatchlistListResponse = {
  user_id: string;
  symbols: string[];
  total: number;
};

function buildAuthHeaders() {
  const token = getAccessToken();
  if (!token) {
    throw new Error("AUTH_REQUIRED");
  }

  return {
    Authorization: `Bearer ${token}`,
  };
}

function handleAuthError(responseText: string) {
  if (
    responseText.includes("Missing Authorization header") ||
    responseText.includes("Invalid Authorization header") ||
    responseText.includes("Invalid or expired token")
  ) {
    throw new Error("AUTH_REQUIRED");
  }
}

export async function getWatchlist(): Promise<WatchlistListResponse> {
  const response = await fetch(`${API_BASE_URL}/watchlists`, {
    method: "GET",
    cache: "no-store",
    headers: buildAuthHeaders(),
  });

  if (!response.ok) {
    const text = await response.text();
    handleAuthError(text);
    throw new Error(`Failed to fetch watchlist: ${response.status} ${text}`);
  }

  return response.json();
}

export async function getWatchlistStatus(symbol: string): Promise<WatchlistStatusResponse> {
  const response = await fetch(`${API_BASE_URL}/watchlists/${symbol}`, {
    method: "GET",
    cache: "no-store",
    headers: buildAuthHeaders(),
  });

  if (!response.ok) {
    const text = await response.text();
    handleAuthError(text);
    throw new Error(`Failed to fetch watchlist status: ${response.status} ${text}`);
  }

  return response.json();
}

export async function addWatchlist(symbol: string): Promise<WatchlistStatusResponse> {
  const response = await fetch(`${API_BASE_URL}/watchlists/${symbol}`, {
    method: "POST",
    cache: "no-store",
    headers: buildAuthHeaders(),
  });

  if (!response.ok) {
    const text = await response.text();
    handleAuthError(text);
    throw new Error(`Failed to add watchlist: ${response.status} ${text}`);
  }

  return response.json();
}

export async function removeWatchlist(symbol: string): Promise<WatchlistStatusResponse> {
  const response = await fetch(`${API_BASE_URL}/watchlists/${symbol}`, {
    method: "DELETE",
    cache: "no-store",
    headers: buildAuthHeaders(),
  });

  if (!response.ok) {
    const text = await response.text();
    handleAuthError(text);
    throw new Error(`Failed to remove watchlist: ${response.status} ${text}`);
  }

  return response.json();
}