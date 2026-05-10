export type MarketIndex = {
  symbol: string;
  name: string;
  last_price: number | null;
  change: number | null;
  change_pct: number | null;
  open: number | null;
  high: number | null;
  low: number | null;
  reference_price: number | null;
  volume: number | null;
  snapshot_time: string;
};

export type DashboardOverviewResponse = {
  indices: MarketIndex[];
  top_gainers: unknown[];
  top_losers: unknown[];
  top_value: unknown[];
  top_volume: unknown[];
  foreign_buy: unknown[];
  foreign_sell: unknown[];
  block_trades: unknown[];
  market_news: unknown[];
  events: unknown[];
};

export type TopMoverItem = {
  symbol: string | null;
  exchange?: string | null;
  price: number | null;
  change: number | null;
  change_pct: number | null;
  value: number | null;
  avg_volume_20d?: number | null;
  volume_spike_20d_pct?: number | null;
  last_updated?: string | null;
};

export type TopMoversResponse = {
  index: string | null;
  limit: number;
  gainers: TopMoverItem[];
  losers: TopMoverItem[];
  top_value: TopMoverItem[];
  top_volume: TopMoverItem[];
};

export type RecentArticleItem = {
  title: string | null;
  summary: string | null;
  source: string | null;
  published_at: string | null;
  url: string | null;
  category?: string | null;
  image_url?: string | null;
};

export type RecentArticlesResponse = {
  articles: RecentArticleItem[];
};

export type DashboardWatchlistItem = {
  symbol: string | null;
  company_name: string | null;
  industry: string | null;
  exchange: string | null;
  price: number | null;
  change_value: number | null;
  change_pct: number | null;
  signal: "BUY" | "HOLD" | "SELL";
  action: string | null;
  target: number | null;
  stoploss: number | null;
  entry_price: number | null;
  holding: boolean;
  candle_state: string | null;
  signal_code: string | null;
  signal_side?: string | null;
};

export type DashboardWatchlistResponse = {
  summary: {
    total: number;
    buy: number;
    hold: number;
    sell: number;
    failed?: number;
  };
  items: DashboardWatchlistItem[];
  errors?: Array<{
    symbol: string;
    error: string;
  }>;
};

export type MarketInsightResponse = {
  market_view: {
    label: string;
    summary: string;
  };
  indices: Array<{
    symbol: string;
    name: string | null;
    last_price: number | null;
    change: number | null;
    change_pct: number | null;
    label: string;
    summary: string;
  }>;
  breadth: {
    advancers: number;
    decliners: number;
    unchanged: number;
  };
  top_industries: Array<{
    industry: string | null;
    count: number;
    avg_change_pct: number | null;
    symbols: Array<{
      symbol: string | null;
      change_pct: number | null;
    }>;
  }>;
  weak_industries: Array<{
    industry: string | null;
    count: number;
    avg_change_pct: number | null;
    symbols: Array<{
      symbol: string | null;
      change_pct: number | null;
    }>;
  }>;
};

export type NewsEventItem = {
  id?: string | number;
  title: string;
  summary?: string | null;
  description?: string | null;
  source?: string | null;
  published_at?: string | null;
  event_time?: string | null;
  url?: string | null;
  image_url?: string | null;
  symbol?: string | null;
  category?: string | null;
};