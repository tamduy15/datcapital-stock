#!/usr/bin/env bash
set -euo pipefail

cd ~/projects/datcapital-stock/backend

OUT_DIR="storage/audits"
mkdir -p "$OUT_DIR"

TS="$(date +%Y%m%d_%H%M%S)"
OUT="$OUT_DIR/backend_full_audit_$TS.txt"

API="${API:-http://127.0.0.1:8000/api/v1}"
SYMBOL="${SYMBOL:-FPT}"
TOKEN="${TOKEN:-}"

{
echo "######################################################################"
echo "# DATCAP BACKEND FULL AUDIT"
echo "# generated_at: $(date -Is)"
echo "# api: $API"
echo "# symbol: $SYMBOL"
echo "######################################################################"

echo ""
echo "======================================================================"
echo "0. ENVIRONMENT"
echo "======================================================================"
pwd
python --version || true
which python || true
echo "APP_ENV=${APP_ENV:-}"
echo "PYTHONPATH=${PYTHONPATH:-}"

echo ""
echo "======================================================================"
echo "1. GIT / FILE STATE"
echo "======================================================================"
git rev-parse --show-toplevel 2>/dev/null || true
git branch --show-current 2>/dev/null || true
git status --short 2>/dev/null || true

echo ""
echo "======================================================================"
echo "2. IMPORTANT FILE TREE"
echo "======================================================================"
find app scripts -maxdepth 4 -type f \( \
  -iname "*.py" -o \
  -iname "*.sql" -o \
  -iname "*.sh" \
\) | sort | sed -n '1,500p'

echo ""
echo "======================================================================"
echo "3. ROUTES / API DEFINITIONS"
echo "======================================================================"
grep -R "@router\.\|APIRouter\|include_router" -n app/api app/main.py \
  --include="*.py" \
  --exclude-dir="__pycache__" \
  | sort || true

echo ""
echo "======================================================================"
echo "4. SERVICE / REPO MAP FOR CORE DOMAINS"
echo "======================================================================"
grep -R "def .*screener\|def .*watchlist\|def .*signal\|def .*notification\|def .*market\|def .*insight\|def .*ranking\|def .*quote\|def .*chart\|def .*stock\|class .*Notification\|class .*Watchlist" -n app scripts \
  --include="*.py" \
  --exclude-dir="__pycache__" \
  --exclude="*.pyc" \
  | sed -n '1,800p' || true

echo ""
echo "======================================================================"
echo "5. IMPORT MAP FOR DATA SOURCES"
echo "======================================================================"
echo "--- vnstock imports ---"
grep -R "from vnstock\|import vnstock\|vnstock_data\|vnstock_pipeline" -n app scripts \
  --include="*.py" \
  --exclude-dir="__pycache__" \
  | sed -n '1,500p' || true

echo ""
echo "--- dnse imports / websocket / stream ---"
grep -R "dnse\|DNSE\|subscribe_trades\|subscribe_quotes\|subscribe_ohlc\|subscribe_market_index\|subscribe_sec_def\|ws-openapi" -n app scripts external_dnse_openapi_sdk 2>/dev/null \
  --include="*.py" \
  --exclude-dir="__pycache__" \
  | sed -n '1,800p' || true

echo ""
echo "--- redis usage ---"
grep -R "redis_get_json\|redis_set_json\|Redis\|redis-cli\|dc:" -n app scripts \
  --include="*.py" \
  --include="*.sh" \
  --exclude-dir="__pycache__" \
  | sed -n '1,800p' || true

echo ""
echo "======================================================================"
echo "6. DATABASE ENV KEYS, MASKED"
echo "======================================================================"
python - <<'PY'
import os
from pathlib import Path
from dotenv import load_dotenv

if Path(".env").exists():
    load_dotenv(dotenv_path=".env", override=False)

keys = []
for k in sorted(os.environ):
    u = k.upper()
    if any(x in u for x in ["DATABASE", "POSTGRES", "DUCKDB", "REDIS", "VNSTOCK", "DNSE"]):
        v = os.environ.get(k, "")
        if not v:
            shown = ""
        elif "://" in v:
            shown = v.split("://", 1)[0] + "://***"
        elif any(x in u for x in ["KEY", "TOKEN", "PASSWORD", "SECRET"]):
            shown = "***"
        else:
            shown = v
        keys.append((k, shown))

for k, v in keys:
    print(f"{k}={v}")
PY

echo ""
echo "======================================================================"
echo "7. POSTGRES TABLES / COLUMNS / COUNTS"
echo "======================================================================"
python - <<'PY'
from app.db.postgres_sync import get_postgres_connection

with get_postgres_connection() as con:
    with con.cursor() as cur:
        cur.execute("""
            SELECT table_schema, table_name
            FROM information_schema.tables
            WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
              AND table_type='BASE TABLE'
            ORDER BY table_schema, table_name
        """)
        tables = cur.fetchall()

        def get(row, key, idx):
            return row.get(key) if isinstance(row, dict) else row[idx]

        print("=== TABLES ===")
        table_list = []
        for row in tables:
            schema = get(row, "table_schema", 0)
            table = get(row, "table_name", 1)
            table_list.append((schema, table))
            print(f"{schema}.{table}")

        print("\n=== COLUMNS + COUNTS ===")
        for schema, table in table_list:
            print(f"\n[{schema}.{table}]")
            try:
                cur.execute("""
                    SELECT column_name, data_type, is_nullable
                    FROM information_schema.columns
                    WHERE table_schema=%s AND table_name=%s
                    ORDER BY ordinal_position
                """, (schema, table))
                cols = cur.fetchall()
                for c in cols:
                    col = get(c, "column_name", 0)
                    typ = get(c, "data_type", 1)
                    nullable = get(c, "is_nullable", 2)
                    print(f"  {col}: {typ}, nullable={nullable}")

                cur.execute(f'SELECT count(*) AS c FROM "{schema}"."{table}"')
                count_row = cur.fetchone()
                count = get(count_row, "c", 0)
                print(f"  ROW_COUNT={count}")
            except Exception as exc:
                print("  ERROR:", repr(exc))
PY

echo ""
echo "======================================================================"
echo "8. POSTGRES CORE SAMPLE DATA"
echo "======================================================================"
python - <<'PY'
from app.db.postgres_sync import get_postgres_connection

symbols = ["FPT", "HPG", "VIC", "TCB", "HDB", "LPB", "VVS"]

queries = {
    "company_master": """
        SELECT *
        FROM company_master
        WHERE UPPER(symbol) = ANY(%s)
        ORDER BY symbol
        LIMIT 20
    """,
    "screener_snapshot_latest_mid_d": """
        SELECT *
        FROM screener_snapshot_latest
        WHERE UPPER(symbol) = ANY(%s)
          AND UPPER(COALESCE(mode,''))='MID'
          AND UPPER(COALESCE(timeframe,''))='D'
        ORDER BY symbol
        LIMIT 20
    """,
    "watchlist_tables": """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema='public'
          AND table_name ILIKE '%%watch%%'
        ORDER BY table_name
    """,
    "notification_tables": """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema='public'
          AND (
            table_name ILIKE '%%notif%%'
            OR table_name ILIKE '%%alert%%'
            OR table_name ILIKE '%%message%%'
          )
        ORDER BY table_name
    """,
}

with get_postgres_connection() as con:
    with con.cursor() as cur:
        for name, sql in queries.items():
            print(f"\n=== {name} ===")
            try:
                if "%s" in sql:
                    cur.execute(sql, ([s.upper() for s in symbols],))
                else:
                    cur.execute(sql)
                rows = cur.fetchall()
                print("rows:", len(rows))
                for row in rows[:10]:
                    print(dict(row) if isinstance(row, dict) else row)
            except Exception as exc:
                print("ERROR:", repr(exc))
PY

echo ""
echo "======================================================================"
echo "9. DUCKDB / SQLITE FILES + TABLES"
echo "======================================================================"
find . -type f \( -iname "*.duckdb" -o -iname "*.db" -o -iname "*.sqlite" -o -iname "*.sqlite3" \) | sort || true

python - <<'PY'
from pathlib import Path

try:
    import duckdb
except Exception as exc:
    print("duckdb import error:", repr(exc))
    raise SystemExit

paths = sorted(
    list(Path(".").rglob("*.duckdb")) +
    list(Path(".").rglob("*.db"))
)

for path in paths:
    print(f"\n=== DB FILE: {path} ===")
    try:
        con = duckdb.connect(str(path), read_only=True)
        tables = con.execute("show tables").fetchall()
        print("tables:", tables)
        for (table,) in tables[:50]:
            print(f"\n[{table}]")
            try:
                desc = con.execute(f"describe {table}").fetchall()
                for row in desc:
                    print(row)
                count = con.execute(f"select count(*) from {table}").fetchone()[0]
                print("ROW_COUNT=", count)
            except Exception as exc:
                print("TABLE_ERROR:", repr(exc))
        con.close()
    except Exception as exc:
        print("OPEN_ERROR:", repr(exc))
PY

echo ""
echo "======================================================================"
echo "10. REDIS KEY SUMMARY"
echo "======================================================================"
redis-cli ping || true

echo ""
echo "--- dc key prefixes ---"
redis-cli --scan --pattern "dc:*" \
  | awk -F: '{print $1":"$2":"$3}' \
  | sort \
  | uniq -c \
  | sort -nr \
  | head -120 || true

echo ""
echo "--- selected keys ---"
for k in \
  dc:universe:realtime \
  dc:quote:$SYMBOL \
  dc:snapshot:quote:$SYMBOL \
  dc:ohlc_live:$SYMBOL:1 \
  dc:signal:$SYMBOL:mid:D \
  dc:index:VNINDEX \
  dc:snapshot:index:VNINDEX \
  dc:cache:stock_detail:$SYMBOL \
  dc:cache:stock_chart:$SYMBOL:mid:D \
  dc:cache:stock_analysis:$SYMBOL:mid:D
do
  echo ""
  echo "===== $k ====="
  redis-cli GET "$k" | python -m json.tool 2>/dev/null || redis-cli GET "$k" || true
done

echo ""
echo "======================================================================"
echo "11. API PERFORMANCE + SAMPLE PAYLOADS"
echo "======================================================================"
for url in \
  "$API/dashboard/overview" \
  "$API/dashboard/market-insight" \
  "$API/dashboard/top-movers?index=VNINDEX&limit=8" \
  "$API/stocks/$SYMBOL" \
  "$API/stocks/$SYMBOL/chart?mode=mid&timeframe=D&bars_limit=5" \
  "$API/stocks/$SYMBOL/chart?mode=mid&timeframe=D&bars_limit=700" \
  "$API/stocks/$SYMBOL/analysis?mode=mid&timeframe=D" \
  "$API/screener?limit=20"
do
  echo ""
  echo "===== $url ====="
  curl -o /tmp/datcap_api_audit.json -s -w "PERF time_total=%{time_total}s size=%{size_download} bytes status=%{http_code}\n" "$url" || true
  echo "--- payload preview ---"
  python - <<'PY'
from pathlib import Path
import json
p = Path("/tmp/datcap_api_audit.json")
text = p.read_text(errors="replace") if p.exists() else ""
print(text[:3000])
try:
    data = json.loads(text)
    if isinstance(data, dict):
        print("\n--- top-level keys ---")
        print(list(data.keys())[:50])
except Exception:
    pass
PY
done

echo ""
echo "======================================================================"
echo "12. WATCHLIST API SAMPLE"
echo "======================================================================"
if [ -n "$TOKEN" ]; then
  curl -o /tmp/datcap_watchlist_audit.json -s -w "PERF time_total=%{time_total}s size=%{size_download} bytes status=%{http_code}\n" \
    "$API/dashboard/watchlist" \
    -H "Authorization: Bearer $TOKEN" || true

  python - <<'PY'
from pathlib import Path
text = Path("/tmp/datcap_watchlist_audit.json").read_text(errors="replace")
print(text[:5000])
PY
else
  echo "TOKEN is empty. Set TOKEN='...' before running to audit watchlist API."
fi

echo ""
echo "======================================================================"
echo "13. HEADER VS CHART CONSISTENCY"
echo "======================================================================"
python - <<PY
import requests, json

api = "$API"
symbol = "$SYMBOL"

try:
    detail = requests.get(f"{api}/stocks/{symbol}", timeout=20).json()
    chart = requests.get(f"{api}/stocks/{symbol}/chart?mode=mid&timeframe=D&bars_limit=5", timeout=20).json()

    h = detail.get("header") or {}
    bars = chart.get("bars") or []
    last = bars[-1] if bars else {}

    print("HEADER")
    for k in ["price", "open", "high", "low", "reference_price", "change_value", "change_pct"]:
        print(k, "=", h.get(k))

    print()
    print("CHART_LAST")
    for k in ["time", "open", "high", "low", "close", "volume"]:
        print(k, "=", last.get(k))

    print()
    print("CONSISTENCY")
    print("price_vs_close_diff =", None if h.get("price") is None or last.get("close") is None else h.get("price") - last.get("close"))
    print("open_match =", h.get("open") == last.get("open"))
    print("high_match =", h.get("high") == last.get("high"))
    print("low_match =", h.get("low") == last.get("low"))
except Exception as exc:
    print("ERROR:", repr(exc))
PY

echo ""
echo "======================================================================"
echo "14. NOTIFICATION / ALERT CODE SEARCH"
echo "======================================================================"
grep -R "notification\|notify\|alert\|push\|watchlist.*signal\|admin\|account" -n app scripts \
  --include="*.py" \
  --exclude-dir="__pycache__" \
  --exclude="*.pyc" \
  | sed -n '1,800p' || true

echo ""
echo "======================================================================"
echo "15. SCHEDULER / WORKER / RUNTIME SCRIPTS"
echo "======================================================================"
find scripts -maxdepth 4 -type f \( -iname "*.py" -o -iname "*.sh" \) | sort | sed -n '1,500p'

echo ""
echo "======================================================================"
echo "16. RECENT CACHE / AUDIT KEYS"
echo "======================================================================"
redis-cli --scan --pattern "dc:audit:*" | sort | head -100 || true
redis-cli --scan --pattern "dc:cache:*" | sort | head -100 || true

echo ""
echo "######################################################################"
echo "# END AUDIT"
echo "######################################################################"
} | tee "$OUT"

echo ""
echo "Saved audit to: $OUT"
