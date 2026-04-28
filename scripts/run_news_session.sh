#!/usr/bin/env bash
set -euo pipefail

BACKEND_DIR="/opt/datcapital-stock/backend"
VENV_ACTIVATE="/opt/datcapital-stock/backend/.venv/bin/activate"
LOG_DIR="/opt/datcapital-stock/logs"

mkdir -p "$LOG_DIR"

run_loop() {
  local name="$1"
  local sleep_seconds="$2"
  local start_delay="$3"
  local command="$4"
  local logfile="$5"

  bash -lc "
    cd '$BACKEND_DIR'
    source '$VENV_ACTIVATE'
    sleep '$start_delay'
    while true; do
      echo \"[\$(date '+%F %T')] START $name\" >> '$logfile'
      $command >> '$logfile' 2>&1 || true
      echo \"[\$(date '+%F %T')] END   $name\" >> '$logfile'
      sleep '$sleep_seconds'
    done
  " &
}

run_loop \
  "sync_recent_articles" \
  900 \
  0 \
  "python -m scripts.sync_recent_articles" \
  "$LOG_DIR/news_recent_articles.log"

run_loop \
  "sync_cafef_articles" \
  1800 \
  45 \
  "python -m scripts.sync_cafef_articles" \
  "$LOG_DIR/news_cafef.log"

run_loop \
  "enrich_news_images" \
  900 \
  240 \
  "python -m scripts.enrich_news_images" \
  "$LOG_DIR/news_images.log"

wait
