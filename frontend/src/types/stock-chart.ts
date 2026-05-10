export type StockChartBar = {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number | null;
  candle_color?: string | null;

  signal_label?: string | null;
  signal_side?: "BUY" | "SELL" | null;

  is_holding?: boolean | null;
  entry_date?: string | null;
  entry_price?: number | null;
  exit_date?: string | null;
  exit_price?: number | null;
  bars_held?: number | null;

  stop_loss?: number | null;
  target1?: number | null;
  target2?: number | null;
  target3?: number | null;
  target4?: number | null;
};

export type StockChartPoint = {
  time: string;
  value: number;
};

export type StockChartMarker = {
  time: string;
  side: "BUY" | "SELL";
  color: string;
  digit: string;
  signal_code: string;
  price: number | null;
  anchor_price: number | null;
};

export type StockChartResponse = {
  symbol: string;
  mode: string;
  timeframe: string;
  bars: StockChartBar[];
  ma_lines: {
    ma10: StockChartPoint[];
    ma20: StockChartPoint[];
    ma50: StockChartPoint[];
    ma150: StockChartPoint[];
    ma200: StockChartPoint[];
  };
  trailing_stop: StockChartPoint[];
  base_zone: Array<{
    time: string;
    low: number;
    high: number;
    is_tight: boolean;
    cloud_color: string;
  }>;
  markers: StockChartMarker[];
  current_position: {
    holding: boolean;
    signal_code: string | null;
    signal_side: string | null;
    candle_state: string | null;
    entry_price: number | null;
    trailing_stop: number | null;
  };
  target_levels: {
    entry_price: number | null;
    stop_loss: number | null;
    target1: number | null;
    target2: number | null;
    target3: number | null;
    target4: number | null;
  };
};