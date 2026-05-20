CREATE TEMP TABLE top_movers_base AS
SELECT
    s.symbol,
    COALESCE(q.exchange, s.exchange) AS exchange,
    COALESCE(q.last_price, s.price) AS price,
    COALESCE(q.change, s.change_value) AS change,
    COALESCE(q.change_pct, s.change_pct) AS change_pct,
    COALESCE(
        q.value,
        COALESCE(q.last_price, s.price, 0) * COALESCE(q.volume, s.volume, 0)
    ) AS value,
    COALESCE(q.volume, s.volume) AS volume,
    s.industry,
    COALESCE(q.snapshot_time, s.snapshot_time) AS last_updated
FROM screener_snapshot_latest s
LEFT JOIN quote_snapshot_latest q
  ON UPPER(q.symbol) = UPPER(s.symbol)
WHERE UPPER(s.mode) = 'MID'
  AND UPPER(s.timeframe) = 'D'
  AND s.symbol IS NOT NULL
  AND TRIM(s.symbol) <> '';

COPY (
    SELECT * FROM top_movers_base
    WHERE UPPER(COALESCE(exchange, '')) IN ('HSX', 'HOSE')
    ORDER BY change_pct DESC NULLS LAST, volume DESC NULLS LAST, symbol ASC
    LIMIT 20
) TO 'data/snapshots/tmp/VNINDEX_gainers.csv' (HEADER, DELIMITER ',');

COPY (
    SELECT * FROM top_movers_base
    WHERE UPPER(COALESCE(exchange, '')) IN ('HSX', 'HOSE')
    ORDER BY change_pct ASC NULLS LAST, volume DESC NULLS LAST, symbol ASC
    LIMIT 20
) TO 'data/snapshots/tmp/VNINDEX_losers.csv' (HEADER, DELIMITER ',');

COPY (
    SELECT * FROM top_movers_base
    WHERE UPPER(COALESCE(exchange, '')) IN ('HSX', 'HOSE')
    ORDER BY value DESC NULLS LAST, change_pct DESC NULLS LAST, symbol ASC
    LIMIT 20
) TO 'data/snapshots/tmp/VNINDEX_top_value.csv' (HEADER, DELIMITER ',');

COPY (
    SELECT * FROM top_movers_base
    WHERE UPPER(COALESCE(exchange, '')) IN ('HSX', 'HOSE')
    ORDER BY volume DESC NULLS LAST, change_pct DESC NULLS LAST, symbol ASC
    LIMIT 20
) TO 'data/snapshots/tmp/VNINDEX_top_volume.csv' (HEADER, DELIMITER ',');

COPY (
    SELECT * FROM top_movers_base
    WHERE UPPER(COALESCE(exchange, '')) = 'HNX'
    ORDER BY change_pct DESC NULLS LAST, volume DESC NULLS LAST, symbol ASC
    LIMIT 20
) TO 'data/snapshots/tmp/HNXINDEX_gainers.csv' (HEADER, DELIMITER ',');

COPY (
    SELECT * FROM top_movers_base
    WHERE UPPER(COALESCE(exchange, '')) = 'HNX'
    ORDER BY change_pct ASC NULLS LAST, volume DESC NULLS LAST, symbol ASC
    LIMIT 20
) TO 'data/snapshots/tmp/HNXINDEX_losers.csv' (HEADER, DELIMITER ',');

COPY (
    SELECT * FROM top_movers_base
    WHERE UPPER(COALESCE(exchange, '')) = 'HNX'
    ORDER BY value DESC NULLS LAST, change_pct DESC NULLS LAST, symbol ASC
    LIMIT 20
) TO 'data/snapshots/tmp/HNXINDEX_top_value.csv' (HEADER, DELIMITER ',');

COPY (
    SELECT * FROM top_movers_base
    WHERE UPPER(COALESCE(exchange, '')) = 'HNX'
    ORDER BY volume DESC NULLS LAST, change_pct DESC NULLS LAST, symbol ASC
    LIMIT 20
) TO 'data/snapshots/tmp/HNXINDEX_top_volume.csv' (HEADER, DELIMITER ',');

COPY (
    SELECT * FROM top_movers_base
    WHERE UPPER(COALESCE(exchange, '')) = 'UPCOM'
    ORDER BY change_pct DESC NULLS LAST, volume DESC NULLS LAST, symbol ASC
    LIMIT 20
) TO 'data/snapshots/tmp/UPCOMINDEX_gainers.csv' (HEADER, DELIMITER ',');

COPY (
    SELECT * FROM top_movers_base
    WHERE UPPER(COALESCE(exchange, '')) = 'UPCOM'
    ORDER BY change_pct ASC NULLS LAST, volume DESC NULLS LAST, symbol ASC
    LIMIT 20
) TO 'data/snapshots/tmp/UPCOMINDEX_losers.csv' (HEADER, DELIMITER ',');

COPY (
    SELECT * FROM top_movers_base
    WHERE UPPER(COALESCE(exchange, '')) = 'UPCOM'
    ORDER BY value DESC NULLS LAST, change_pct DESC NULLS LAST, symbol ASC
    LIMIT 20
) TO 'data/snapshots/tmp/UPCOMINDEX_top_value.csv' (HEADER, DELIMITER ',');

COPY (
    SELECT * FROM top_movers_base
    WHERE UPPER(COALESCE(exchange, '')) = 'UPCOM'
    ORDER BY volume DESC NULLS LAST, change_pct DESC NULLS LAST, symbol ASC
    LIMIT 20
) TO 'data/snapshots/tmp/UPCOMINDEX_top_volume.csv' (HEADER, DELIMITER ',');
