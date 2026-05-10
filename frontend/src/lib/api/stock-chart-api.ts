import type { StockChartResponse } from "@/types/stock-chart";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "https://api.datcap.com.vn/api/v1";

export async function getStockChart(
  symbol: string,
  mode: "short" | "mid" = "mid",
  timeframe: "D" | "W" | "M" = "D"
): Promise<StockChartResponse> {
  let response: Response;

  try {
    response = await fetch(
      `${API_BASE_URL}/stocks/${symbol}/chart?mode=${mode}&timeframe=${timeframe}`,
      {
        method: "GET",
        cache: "no-store",
      }
    );
  } catch (error) {
    console.error("Network error when fetching stock chart", {
      apiBaseUrl: API_BASE_URL,
      symbol,
      mode,
      timeframe,
      error,
    });
    throw error;
  }

  if (!response.ok) {
    const text = await response.text();
    console.error("Stock chart API returned non-OK response", {
      status: response.status,
      body: text,
    });
    throw new Error(`Failed to fetch stock chart: ${response.status}`);
  }

  return response.json();
}