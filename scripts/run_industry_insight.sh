#!/usr/bin/env bash
set -euo pipefail

cd /opt/datcapital-stock/backend
source /opt/datcapital-stock/backend/.venv/bin/activate

mkdir -p /opt/datcapital-stock/logs

while true; do
  echo "[$(date '+%F %T')] START sync_industry_insight" >> /opt/datcapital-stock/logs/industry_insight.log
  flock -n /tmp/datcapital_industry_insight.lock \
    python -m scripts.sync_industry_insight >> /opt/datcapital-stock/logs/industry_insight.log 2>&1 || true
  echo "[$(date '+%F %T')] END   sync_industry_insight" >> /opt/datcapital-stock/logs/industry_insight.log
  sleep 180
done