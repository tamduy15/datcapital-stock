export type ScreenerItem = {
  symbol: string | null;
  company_name: string | null;
  industry: string | null;
  exchange: string | null;
  price: number | null;
  change_pct: number | null;
  signal: "BUY" | "HOLD" | "SELL";
  signal_code: string | null;
  action: string | null;
  entry_price: number | null;
  target1: number | null;
  target2: number | null;
  target3: number | null;
  stop_loss: number | null;
  holding: boolean;
  last_signal_label: string | null;
  last_signal_time: string | null;
  last_volume: number | null;
  snapshot_time: string | null;
};

export type ScreenerResponse = {
  summary: {
    total: number;
    buy: number;
    hold: number;
    sell: number;
    failed: number;
  };
  items: ScreenerItem[];
  errors: Array<{ symbol: string; error: string }>;
  filters: {
    mode: string;
    timeframe: string;
    signal: string | null;
    signal_code: string | null;
    exchange: string | null;
    industry: string | null;
    holding: string | null;
    keyword: string | null;
    lookback: number;
    system_side: string | null;
    price_rule: string | null;
    volume_rule: string | null;
    ma_rule: string | null;
    macd_rule: string | null;
    bb_rule: string | null;
    rsi_rule: string | null;
    psar_rule: string | null;
    ichimoku_rule: string | null;
    sort_by: string | null;
  };
  meta?: {
    industries: string[];
    default_sort?: string;
  };
};