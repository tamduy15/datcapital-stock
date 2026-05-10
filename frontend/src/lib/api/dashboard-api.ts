import type {
  DashboardOverviewResponse,
  TopMoversResponse,
  RecentArticlesResponse,
  DashboardWatchlistResponse,
  MarketInsightResponse,
} from "@/types/dashboard";
import { getAccessToken } from "@/lib/auth-storage";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "https://api.datcap.com.vn/api/v1";

async function extractApiError(response: Response, fallback: string) {
  const text = await response.text();

  try {
    const parsed = JSON.parse(text);
    if (parsed?.detail && typeof parsed.detail === "string") {
      return parsed.detail;
    }
  } catch {}

  return text || fallback;
}

export async function getDashboardOverview(): Promise<DashboardOverviewResponse> {
  const response = await fetch(`${API_BASE_URL}/dashboard/overview`, {
    method: "GET",
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(`Failed to fetch dashboard overview: ${response.status}`);
  }

  return response.json();
}

export async function getMarketInsight(): Promise<MarketInsightResponse> {
  const response = await fetch(`${API_BASE_URL}/dashboard/market-insight`, {
    method: "GET",
    cache: "no-store",
  });

  if (!response.ok) {
    const message = await extractApiError(response, "Không tải được nhận định thị trường");
    throw new Error(message);
  }

  return response.json();
}

export async function getDashboardWatchlist(): Promise<DashboardWatchlistResponse> {
  const token = getAccessToken();
  if (!token) {
    throw new Error("AUTH_REQUIRED");
  }

  const response = await fetch(`${API_BASE_URL}/dashboard/watchlist`, {
    method: "GET",
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const message = await extractApiError(
      response,
      "Không tải được watchlist dashboard"
    );

    if (
      message.includes("Missing Authorization header") ||
      message.includes("Invalid Authorization header") ||
      message.includes("Invalid or expired token")
    ) {
      throw new Error("AUTH_REQUIRED");
    }

    throw new Error(message);
  }

  return response.json();
}

export async function getTopMovers(
  index = "VNINDEX",
  limit = 4
): Promise<TopMoversResponse> {
  const response = await fetch(
    `${API_BASE_URL}/dashboard/top-movers?index=${index}&limit=${limit}`,
    {
      method: "GET",
      cache: "no-store",
    }
  );

  if (!response.ok) {
    throw new Error(`Failed to fetch top movers: ${response.status}`);
  }

  return response.json();
}

export async function getRecentArticles(
  limit = 6
): Promise<RecentArticlesResponse> {
  const response = await fetch(
    `${API_BASE_URL}/dashboard/recent-articles?limit=${limit}`,
    {
      method: "GET",
      cache: "no-store",
    }
  );

  if (!response.ok) {
    throw new Error(`Failed to fetch recent articles: ${response.status}`);
  }

  return response.json();
}