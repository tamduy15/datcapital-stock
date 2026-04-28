#!/usr/bin/env bash
set -euo pipefail

cd /opt/datcapital-stock/backend
source /opt/datcapital-stock/backend/.venv/bin/activate

mkdir -p /opt/datcapital-stock/logs

while true; do
  echo "[$(date '+%F %T')] START build_live_rankings" >> /opt/datcapital-stock/logs/live_ranking_builder.log
  flock -n /tmp/datcapital_live_ranking_builder.lock \
    python -m scripts.build_live_rankings >> /opt/datcapital-stock/logs/live_ranking_builder.log 2>&1 || true
  echo "[$(date '+%F %T')] END   build_live_rankings" >> /opt/datcapital-stock/logs/live_ranking_builder.log
  sleep 15
done