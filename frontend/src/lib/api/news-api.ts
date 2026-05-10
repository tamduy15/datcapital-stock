import type { NewsListResponse } from "@/types/news";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "https://api.datcap.com.vn/api/v1";

export async function getNewsArticles(limit: number = 30): Promise<NewsListResponse> {
  const response = await fetch(
    `${API_BASE_URL}/dashboard/recent-articles?limit=${limit}`,
    {
      method: "GET",
      cache: "no-store",
    }
  );

  if (!response.ok) {
    const text = await response.text();
    throw new Error(`Failed to fetch news articles: ${response.status} ${text}`);
  }

  return response.json();
}