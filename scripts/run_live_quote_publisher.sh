#!/usr/bin/env bash
set -euo pipefail

cd /opt/datcapital-stock/backend
source /opt/datcapital-stock/backend/.venv/bin/activate

mkdir -p /opt/datcapital-stock/logs

while true; do
  echo "[$(date '+%F %T')] START publish_live_quotes" >> /opt/datcapital-stock/logs/live_quote_publisher.log
  flock -n /tmp/datcapital_live_quote_publisher.lock \
    python -m scripts.publish_live_quotes >> /opt/datcapital-stock/logs/live_quote_publisher.log 2>&1 || true
  echo "[$(date '+%F %T')] END   publish_live_quotes" >> /opt/datcapital-stock/logs/live_quote_publisher.log
  sleep 15
done