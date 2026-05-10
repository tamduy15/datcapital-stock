export type StockSearchItem = {
  symbol: string | null;
  company_name: string | null;
  industry: string | null;
  exchange: string | null;
};

export type StockSearchResponse = {
  query: string;
  items: StockSearchItem[];
};

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "https://api.datcap.com.vn/api/v1";

export async function searchStocks(q: string, limit = 8): Promise<StockSearchResponse> {
  const search = new URLSearchParams();
  search.set("q", q);
  search.set("limit", String(limit));

  const response = await fetch(`${API_BASE_URL}/stocks/search?${search.toString()}`, {
    method: "GET",
    cache: "no-store",
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(`Failed to search stocks: ${response.status} ${text}`);
  }

  return response.json();
}