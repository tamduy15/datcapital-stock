#!/usr/bin/env bash
set -euo pipefail

cd /opt/datcapital-stock/backend
source /opt/datcapital-stock/backend/.venv/bin/activate

mkdir -p /opt/datcapital-stock/logs

while true; do
  echo "[$(date '+%F %T')] START sync_insights_rankings" >> /opt/datcapital-stock/logs/insights_rankings.log
  flock -n /tmp/datcapital_insights_rankings.lock \
    python -m scripts.sync_insights_rankings >> /opt/datcapital-stock/logs/insights_rankings.log 2>&1 || true
  echo "[$(date '+%F %T')] END   sync_insights_rankings" >> /opt/datcapital-stock/logs/insights_rankings.log
  sleep 60
done