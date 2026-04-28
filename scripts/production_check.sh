#!/usr/bin/env bash
set -u
set -o pipefail

PROJECT_ROOT="/opt/datcapital-stock"
BACKEND_DIR="$PROJECT_ROOT/backend"
DB_PATH="$BACKEND_DIR/data/datcapital.duckdb"

FRONTEND_URL="${FRONTEND_URL:-https://datcap.com.vn}"
API_HEALTH_URL="${API_HEALTH_URL:-https://api.datcap.com.vn/health}"

TEST_SYMBOL="${1:-HPG}"
FRESHNESS_MINUTES="${FRESHNESS_MINUTES:-20}"
LOG_WINDOW="${LOG_WINDOW:-30 minutes ago}"

PASS_COUNT=0
WARN_COUNT=0
FAIL_COUNT=0

if [[ -t 1 ]]; then
  C_RESET="$(printf '\033[0m')"
  C_BOLD="$(printf '\033[1m')"
  C_RED="$(printf '\033[31m')"
  C_GREEN="$(printf '\033[32m')"
  C_YELLOW="$(printf '\033[33m')"
  C_BLUE="$(printf '\033[34m')"
  C_CYAN="$(printf '\033[36m')"
else
  C_RESET=""
  C_BOLD=""
  C_RED=""
  C_GREEN=""
  C_YELLOW=""
  C_BLUE=""
  C_CYAN=""
fi

pass() {
  echo -e "${C_GREEN}[PASS]${C_RESET} $1"
  PASS_COUNT=$((PASS_COUNT + 1))
}

warn() {
  echo -e "${C_YELLOW}[WARN]${C_RESET} $1"
  WARN_COUNT=$((WARN_COUNT + 1))
}

fail() {
  echo -e "${C_RED}[FAIL]${C_RESET} $1"
  FAIL_COUNT=$((FAIL_COUNT + 1))
}

info() {
  echo -e "${C_CYAN}[INFO]${C_RESET} $1"
}

section() {
  echo
  echo -e "${C_BLUE}${C_BOLD}============================================================${C_RESET}"
  echo -e "${C_BLUE}${C_BOLD}$1${C_RESET}"
  echo -e "${C_BLUE}${C_BOLD}============================================================${C_RESET}"
}

kv() {
  printf "%-18s : %s\n" "$1" "$2"
}

check_service_active() {
  local svc="$1"
  if systemctl is-active --quiet "$svc"; then
    pass "service $svc is active"
  else
    fail "service $svc is not active"
    systemctl status "$svc" --no-pager || true
  fi
}

check_service_enabled() {
  local svc="$1"
  if systemctl is-enabled --quiet "$svc"; then
    pass "service $svc is enabled"
  else
    warn "service $svc is not enabled"
  fi
}

get_market_phase() {
  TZ=Asia/Ho_Chi_Minh python3 - << 'PY'
from datetime import datetime
now = datetime.now()
weekday = now.weekday()  # 0=Mon
hhmm = now.hour * 100 + now.minute

if weekday >= 5:
    print("closed")
elif 900 <= hhmm < 1130:
    print("trading")
elif 1130 <= hhmm < 1300:
    print("lunch_break")
elif 1300 <= hhmm < 1500:
    print("trading")
else:
    print("closed")
PY
}

section "1) SYSTEMD SERVICES"

for svc in \
  datcapital-frontend \
  datcapital-backend \
  datcapital-realtime-stream \
  datcapital-day-session \
  datcapital-news-session
do
  check_service_active "$svc"
  check_service_enabled "$svc"
done

section "2) HTTP AND HEALTH"

FRONTEND_STATUS="$(curl -k -L -s -o /dev/null -w "%{http_code}" "$FRONTEND_URL" || echo 000)"
if [[ "$FRONTEND_STATUS" == "200" ]]; then
  pass "frontend returns HTTP 200"
else
  fail "frontend returns HTTP $FRONTEND_STATUS"
fi
kv "frontend_url" "$FRONTEND_URL"

API_HEALTH_BODY="$(curl -k -s "$API_HEALTH_URL" || true)"
if [[ -n "$API_HEALTH_BODY" ]]; then
  pass "api health responded"
else
  fail "api health did not respond"
fi
kv "api_health_url" "$API_HEALTH_URL"
echo "$API_HEALTH_BODY"

section "3) CRON JOBS"

CRON_CONTENT="$(crontab -l 2>/dev/null || true)"
if [[ -n "$CRON_CONTENT" ]]; then
  pass "crontab exists"
else
  warn "no crontab found for current user"
fi

if echo "$CRON_CONTENT" | grep -q "run_night_session.sh"; then
  pass "night session cron found"
else
  warn "night session cron not found"
fi

if echo "$CRON_CONTENT" | grep -q "run_weekend_maintenance.sh"; then
  pass "weekend maintenance cron found"
else
  warn "weekend maintenance cron not found"
fi

echo "$CRON_CONTENT"

section "4) REALTIME STREAM LOG CHECK"

if journalctl -u datcapital-realtime-stream -n 120 --no-pager | grep -q "Subscribed equity universe"; then
  pass "realtime stream subscribed equity universe"
else
  warn "no subscribe equity universe log found in recent lines"
fi

if journalctl -u datcapital-realtime-stream --since "$LOG_WINDOW" --no-pager | grep -q "missing 1 required positional argument: 'data'"; then
  fail "old process(data) signature error found in recent logs"
else
  pass "no old process(data) signature error in recent logs"
fi

if journalctl -u datcapital-realtime-stream --since "$LOG_WINDOW" --no-pager | grep -q "Could not set lock on file"; then
  warn "duckdb lock message found in recent realtime logs"
else
  pass "no duckdb lock message in recent realtime logs"
fi

RECENT_PHASE="$(journalctl -u datcapital-realtime-stream --since "$LOG_WINDOW" --no-pager | grep -E "Market session changed|Current market status" | tail -n 5 || true)"
if [[ -n "$RECENT_PHASE" ]]; then
  info "recent session lines:"
  echo "$RECENT_PHASE"
fi

section "5) QUOTE FRESHNESS"

MARKET_PHASE="$(get_market_phase)"
kv "market_phase" "$MARKET_PHASE"
kv "test_symbol" "$TEST_SYMBOL"
kv "fresh_limit_min" "$FRESHNESS_MINUTES"
kv "log_window" "$LOG_WINDOW"

DB_RESULT="$(
cd "$BACKEND_DIR" && source .venv/bin/activate && python - << PY
import duckdb
from datetime import datetime, timezone

db_path = "$DB_PATH"
symbol = "$TEST_SYMBOL".upper()
freshness_minutes = int("$FRESHNESS_MINUTES")

con = duckdb.connect(db_path)

latest = con.execute("""
select max(snapshot_time) from quote_snapshot_latest
""").fetchone()[0]

symbol_row = con.execute("""
select symbol, last_price, change_pct, volume, snapshot_time
from quote_snapshot_latest
where upper(symbol) = ?
""", [symbol]).fetchone()

con.close()

print("LATEST_TS=", latest)
print("SYMBOL_ROW=", symbol_row)

if latest is None:
    print("LATEST_OK=0")
else:
    latest_dt = latest
    if latest_dt.tzinfo is None:
        latest_dt = latest_dt.replace(tzinfo=timezone.utc)
    now_dt = datetime.now(timezone.utc)
    age_minutes = (now_dt - latest_dt).total_seconds() / 60
    print("AGE_MINUTES=", round(age_minutes, 2))
    print("LATEST_OK=", 1 if age_minutes <= freshness_minutes else 0)

print("SYMBOL_OK=", 1 if symbol_row is not None else 0)
PY
)"

echo "$DB_RESULT"

if echo "$DB_RESULT" | grep -q "SYMBOL_OK= 1"; then
  pass "quote exists for symbol $TEST_SYMBOL"
else
  warn "no quote found for symbol $TEST_SYMBOL"
fi

if echo "$DB_RESULT" | grep -q "LATEST_OK= 1"; then
  pass "quote_snapshot_latest is fresh"
else
  if [[ "$MARKET_PHASE" == "trading" ]]; then
    fail "quote_snapshot_latest is stale during trading hours"
  elif [[ "$MARKET_PHASE" == "lunch_break" ]]; then
    warn "quote_snapshot_latest is stale during lunch break"
  else
    warn "quote_snapshot_latest is stale outside trading hours"
  fi
fi

section "6) API END TO END"

SCREENER_JSON="$(curl -s "http://127.0.0.1:8000/api/v1/screener?mode=mid&timeframe=D&keyword=${TEST_SYMBOL}" || true)"
if [[ -n "$SCREENER_JSON" ]]; then
  pass "screener api responded"
else
  fail "screener api did not respond"
fi
echo "$SCREENER_JSON"

section "7) PROCESS CHECK"

for pattern in \
  "python -m scripts.run_app_realtime_stream" \
  "run_day_session.sh" \
  "run_news_session.sh"
do
  if ps -ef | grep -F "$pattern" | grep -v grep >/dev/null 2>&1; then
    pass "process found: $pattern"
  else
    warn "process not found: $pattern"
  fi
done

section "8) QUICK LOG TAILS"

info "frontend"
journalctl -u datcapital-frontend -n 12 --no-pager || true

info "backend"
journalctl -u datcapital-backend -n 12 --no-pager || true

info "realtime"
journalctl -u datcapital-realtime-stream -n 20 --no-pager || true

section "9) SUMMARY"

echo -e "${C_BOLD}PASS = $PASS_COUNT${C_RESET}"
echo -e "${C_BOLD}WARN = $WARN_COUNT${C_RESET}"
echo -e "${C_BOLD}FAIL = $FAIL_COUNT${C_RESET}"

if [[ "$FAIL_COUNT" -gt 0 ]]; then
  echo
  echo -e "${C_RED}${C_BOLD}FINAL RESULT: production check found errors${C_RESET}"
  exit 2
fi

if [[ "$WARN_COUNT" -gt 0 ]]; then
  echo
  echo -e "${C_YELLOW}${C_BOLD}FINAL RESULT: production check finished with warnings${C_RESET}"
  exit 1
fi

echo
echo -e "${C_GREEN}${C_BOLD}FINAL RESULT: production check passed${C_RESET}"
exit 0