CREATE TABLE IF NOT EXISTS users (
  id VARCHAR PRIMARY KEY,
  full_name VARCHAR,
  phone VARCHAR,
  username VARCHAR UNIQUE,
  password_hash VARCHAR,
  role VARCHAR,
  expires_at TIMESTAMP,
  is_active BOOLEAN DEFAULT TRUE,
  created_at TIMESTAMP DEFAULT current_timestamp,
  updated_at TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE IF NOT EXISTS user_sessions (
  id VARCHAR PRIMARY KEY,
  user_id VARCHAR,
  device_fingerprint VARCHAR,
  refresh_token_hash VARCHAR,
  is_active BOOLEAN DEFAULT TRUE,
  last_seen_at TIMESTAMP,
  created_at TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE IF NOT EXISTS watchlists (
  id VARCHAR PRIMARY KEY,
  user_id VARCHAR,
  symbol VARCHAR,
  created_at TIMESTAMP DEFAULT current_timestamp
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_watchlists_user_symbol
ON watchlists(user_id, symbol);

CREATE TABLE IF NOT EXISTS market_index_snapshot_latest (
  symbol VARCHAR PRIMARY KEY,
  name VARCHAR,
  last_price DOUBLE,
  change DOUBLE,
  change_pct DOUBLE,
  open DOUBLE,
  high DOUBLE,
  low DOUBLE,
  reference_price DOUBLE,
  volume BIGINT,
  snapshot_time TIMESTAMP
);

CREATE TABLE IF NOT EXISTS quote_snapshot_latest (
  symbol VARCHAR PRIMARY KEY,
  exchange VARCHAR,
  last_price DOUBLE,
  change DOUBLE,
  change_pct DOUBLE,
  open DOUBLE,
  high DOUBLE,
  low DOUBLE,
  reference_price DOUBLE,
  volume BIGINT,
  value DOUBLE,
  snapshot_time TIMESTAMP
);

CREATE TABLE IF NOT EXISTS signal_snapshot_latest (
  symbol VARCHAR,
  timeframe VARCHAR,
  mode VARCHAR,
  action VARCHAR,
  candle_state VARCHAR,
  last_signal_label VARCHAR,
  last_signal_time TIMESTAMP,
  signal_side VARCHAR,
  is_buy_signal_today BOOLEAN,
  is_sell_signal_today BOOLEAN,
  is_signal_today BOOLEAN,
  holding BOOLEAN,
  entry_price DOUBLE,
  stop_loss DOUBLE,
  target1 DOUBLE,
  target2 DOUBLE,
  target3 DOUBLE,
  target4 DOUBLE,
  trailing_stop DOUBLE,
  rs_value DOUBLE,
  score DOUBLE,
  snapshot_time TIMESTAMP,
  PRIMARY KEY(symbol, timeframe, mode)
);

CREATE TABLE IF NOT EXISTS screener_snapshot_latest (
  symbol VARCHAR,
  snapshot_time TIMESTAMP,

  company_name VARCHAR,
  exchange VARCHAR,
  industry VARCHAR,
  sector VARCHAR,

  mode VARCHAR,
  timeframe VARCHAR,

  price DOUBLE,
  reference_price DOUBLE,
  change_value DOUBLE,
  change_pct DOUBLE,
  volume BIGINT,
  avg_volume_15 DOUBLE,
  avg_volume_bucket VARCHAR,
  is_volume_spike BOOLEAN,

  signal VARCHAR,
  signal_code VARCHAR,
  signal_side VARCHAR,
  holding BOOLEAN,
  action VARCHAR,

  entry_price DOUBLE,
  stop_loss DOUBLE,
  target1 DOUBLE,
  target2 DOUBLE,
  target3 DOUBLE,
  target4 DOUBLE,
  trailing_stop DOUBLE,

  has_buy_today BOOLEAN,
  has_sell_today BOOLEAN,
  has_buy_5 BOOLEAN,
  has_sell_5 BOOLEAN,
  has_buy_10 BOOLEAN,
  has_sell_10 BOOLEAN,
  has_buy_20 BOOLEAN,
  has_sell_20 BOOLEAN,
  has_buy_60 BOOLEAN,
  has_sell_60 BOOLEAN,

  is_week_high BOOLEAN,
  is_week_low BOOLEAN,
  is_month_high BOOLEAN,
  is_month_low BOOLEAN,
  is_quarter_high BOOLEAN,
  is_quarter_low BOOLEAN,
  is_six_month_high BOOLEAN,
  is_six_month_low BOOLEAN,
  is_year_high BOOLEAN,
  is_year_low BOOLEAN,
  is_all_time_high BOOLEAN,
  is_all_time_low BOOLEAN,

  ma20 DOUBLE,
  ma50 DOUBLE,
  ma100 DOUBLE,
  ma150 DOUBLE,
  ma200 DOUBLE,

  ma50_cross_up_ma200 BOOLEAN,
  ma50_above_ma200 BOOLEAN,
  price_cross_up_ma20 BOOLEAN,
  price_above_ma20 BOOLEAN,
  price_cross_up_ma50 BOOLEAN,
  price_above_ma50 BOOLEAN,
  price_cross_up_ma100 BOOLEAN,
  price_above_ma100 BOOLEAN,
  price_cross_up_ma200 BOOLEAN,
  price_above_ma200 BOOLEAN,

  macd DOUBLE,
  macd_signal DOUBLE,
  macd_cross_up_signal BOOLEAN,
  macd_above_signal BOOLEAN,

  bb_upper DOUBLE,
  bb_middle DOUBLE,
  bb_lower DOUBLE,
  bb_break_upper BOOLEAN,
  bb_break_lower BOOLEAN,
  bb_touch_upper BOOLEAN,
  bb_touch_lower BOOLEAN,

  rsi DOUBLE,
  rsi_ge_70 BOOLEAN,
  rsi_le_30 BOOLEAN,

  psar DOUBLE,
  psar_cross_up BOOLEAN,
  price_above_psar BOOLEAN,

  ichimoku_span_a DOUBLE,
  ichimoku_span_b DOUBLE,
  price_above_ichimoku_cloud BOOLEAN,
  last_signal_label VARCHAR,
  last_signal_time TIMESTAMP,
  signal_snapshot_time TIMESTAMP,
  PRIMARY KEY(symbol, timeframe, mode)
);

CREATE INDEX IF NOT EXISTS idx_screener_snapshot_mode_timeframe
ON screener_snapshot_latest(mode, timeframe);

CREATE INDEX IF NOT EXISTS idx_screener_snapshot_exchange
ON screener_snapshot_latest(exchange);

CREATE INDEX IF NOT EXISTS idx_screener_snapshot_industry
ON screener_snapshot_latest(industry);

CREATE TABLE IF NOT EXISTS company_profile_cache (
  symbol VARCHAR PRIMARY KEY,
  company_name VARCHAR,
  industry VARCHAR,
  sector VARCHAR,
  exchange VARCHAR,
  description TEXT,
  history TEXT,
  charter_capital DOUBLE,
  issued_share DOUBLE,
  source VARCHAR,
  updated_at TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE IF NOT EXISTS company_news_cache (
  symbol VARCHAR,
  title VARCHAR,
  summary TEXT,
  published_at TIMESTAMP,
  source VARCHAR,
  url VARCHAR,
  image_url VARCHAR,
  subtitle VARCHAR,
  fetched_at TIMESTAMP DEFAULT current_timestamp,
  PRIMARY KEY(symbol, url)
);

CREATE TABLE IF NOT EXISTS company_events_cache (
  symbol VARCHAR,
  title VARCHAR,
  summary TEXT,
  published_at TIMESTAMP,
  issue_date TIMESTAMP,
  record_date TIMESTAMP,
  exright_date TIMESTAMP,
  source VARCHAR,
  url VARCHAR,
  event_code VARCHAR,
  ratio DOUBLE,
  value DOUBLE,
  fetched_at TIMESTAMP DEFAULT current_timestamp,
  PRIMARY KEY(symbol, title, published_at)
);

CREATE TABLE IF NOT EXISTS company_reference_cache (
  symbol VARCHAR PRIMARY KEY,
  company_name VARCHAR,
  exchange VARCHAR,
  industry VARCHAR,
  sector VARCHAR,
  updated_at TIMESTAMP DEFAULT current_timestamp
);

CREATE INDEX IF NOT EXISTS idx_company_reference_exchange
ON company_reference_cache(exchange);

CREATE INDEX IF NOT EXISTS idx_company_reference_industry
ON company_reference_cache(industry);

CREATE TABLE IF NOT EXISTS market_ranking_snapshot_latest (
  rank_type VARCHAR,
  market_index VARCHAR,
  symbol VARCHAR,
  exchange VARCHAR,
  price DOUBLE,
  change DOUBLE,
  change_pct DOUBLE,
  value DOUBLE,
  avg_volume_20d BIGINT,
  volume_spike_20d_pct DOUBLE,
  last_updated VARCHAR,
  snapshot_time TIMESTAMP,
  PRIMARY KEY(rank_type, market_index, symbol)
);

CREATE INDEX IF NOT EXISTS idx_market_ranking_type_index
ON market_ranking_snapshot_latest(rank_type, market_index);

CREATE TABLE IF NOT EXISTS news_article_cache (
  url VARCHAR PRIMARY KEY,
  title VARCHAR,
  summary VARCHAR,
  source VARCHAR,
  published_at VARCHAR,
  published_at_ts TIMESTAMP,
  category VARCHAR,
  image_url VARCHAR,
  fetched_at TIMESTAMP DEFAULT current_timestamp
);

CREATE INDEX IF NOT EXISTS idx_news_article_source
ON news_article_cache(source);

CREATE TABLE IF NOT EXISTS notifications (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  type TEXT NOT NULL,
  title TEXT NOT NULL,
  message TEXT NOT NULL,
  href TEXT,
  level TEXT NOT NULL DEFAULT 'info',
  is_read BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMP NOT NULL DEFAULT current_timestamp,
  read_at TIMESTAMP,
  created_by TEXT,
  meta_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_notifications_user_created
ON notifications(user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_notifications_user_unread
ON notifications(user_id, is_read, created_at DESC);

CREATE TABLE IF NOT EXISTS watchlist_notification_state (
  user_id TEXT NOT NULL,
  symbol TEXT NOT NULL,
  last_action TEXT,
  last_signal_label TEXT,
  last_signal_time TEXT,
  last_target1 REAL,
  last_target2 REAL,
  last_target3 REAL,
  last_stop_loss REAL,
  target1_notified BOOLEAN NOT NULL DEFAULT FALSE,
  target2_notified BOOLEAN NOT NULL DEFAULT FALSE,
  target3_notified BOOLEAN NOT NULL DEFAULT FALSE,
  stop_loss_notified BOOLEAN NOT NULL DEFAULT FALSE,
  updated_at TIMESTAMP NOT NULL DEFAULT current_timestamp,
  PRIMARY KEY (user_id, symbol)
);

CREATE INDEX IF NOT EXISTS idx_watchlist_notification_state_user
ON watchlist_notification_state(user_id);

CREATE TABLE IF NOT EXISTS market_notification_state (
  state_key TEXT PRIMARY KEY,
  state_json TEXT,
  updated_at TIMESTAMP NOT NULL DEFAULT current_timestamp
);