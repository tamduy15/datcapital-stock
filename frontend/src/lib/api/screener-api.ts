import type { ScreenerResponse } from "@/types/screener";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "https://api.datcap.com.vn/api/v1";

export async function getScreener(params?: {
  mode?: string;
  timeframe?: string;
  signal?: string;
  signal_code?: string;
  exchange?: string;
  industry?: string;
  holding?: string;
  keyword?: string;
  lookback?: number;
  system_side?: string;
  price_rule?: string;
  volume_rule?: string;
  ma_rule?: string;
  macd_rule?: string;
  bb_rule?: string;
  rsi_rule?: string;
  psar_rule?: string;
  ichimoku_rule?: string;
  sort_by?: string;
}): Promise<ScreenerResponse> {
  const search = new URLSearchParams();

  if (params?.mode) search.set("mode", params.mode);
  if (params?.timeframe) search.set("timeframe", params.timeframe);
  if (params?.signal) search.set("signal", params.signal);
  if (params?.signal_code) search.set("signal_code", params.signal_code);
  if (params?.exchange) search.set("exchange", params.exchange);
  if (params?.industry) search.set("industry", params.industry);
  if (params?.holding) search.set("holding", params.holding);
  if (params?.keyword) search.set("keyword", params.keyword);
  if (params?.lookback != null) search.set("lookback", String(params.lookback));
  if (params?.system_side) search.set("system_side", params.system_side);
  if (params?.price_rule) search.set("price_rule", params.price_rule);
  if (params?.volume_rule) search.set("volume_rule", params.volume_rule);
  if (params?.ma_rule) search.set("ma_rule", params.ma_rule);
  if (params?.macd_rule) search.set("macd_rule", params.macd_rule);
  if (params?.bb_rule) search.set("bb_rule", params.bb_rule);
  if (params?.rsi_rule) search.set("rsi_rule", params.rsi_rule);
  if (params?.psar_rule) search.set("psar_rule", params.psar_rule);
  if (params?.ichimoku_rule) search.set("ichimoku_rule", params.ichimoku_rule);
  if (params?.sort_by) search.set("sort_by", params.sort_by);

  const response = await fetch(`${API_BASE_URL}/screener?${search.toString()}`, {
    method: "GET",
    cache: "no-store",
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(`Failed to fetch screener: ${response.status} ${text}`);
  }

  return response.json();
}

export type ScreenerMetaResponse = {
  industries: string[];
  exchanges: string[];
  available_modes: string[];
  available_timeframes: string[];
};

export async function getScreenerMeta(): Promise<ScreenerMetaResponse> {
  const response = await fetch(`${API_BASE_URL}/screener/meta`, {
    method: "GET",
    cache: "no-store",
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(`Failed to fetch screener meta: ${response.status} ${text}`);
  }

  return response.json();
}