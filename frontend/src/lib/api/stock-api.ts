import type { StockDetailResponse } from "@/types/stock-detail";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "https://api.datcap.com.vn/api/v1";

export async function getStockDetail(symbol: string): Promise<StockDetailResponse> {
  const response = await fetch(`${API_BASE_URL}/stocks/${symbol}`, {
    method: "GET",
    cache: "no-store",
  });

  if (!response.ok) {
    const text = await response.text();
    console.error("Stock detail API returned non-OK response", {
      status: response.status,
      body: text,
      url: `${API_BASE_URL}/stocks/${symbol}`,
    });
    throw new Error(`Failed to fetch stock detail: ${response.status} ${text}`);
  }

  return response.json();
}