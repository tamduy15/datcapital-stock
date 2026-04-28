#!/usr/bin/env bash
set -e

cd /opt/datcapital-stock/backend
source .venv/bin/activate

nohup bash -lc 'cd /opt/datcapital-stock/backend && source .venv/bin/activate && while true; do python -m scripts.sync_hot_signals --limit 80; sleep 45; done' >> /opt/datcapital-stock/logs/day_hot_signals.log 2>&1 &
nohup bash -lc 'cd /opt/datcapital-stock/backend && source .venv/bin/activate && while true; do python -m scripts.sync_market_index_snapshot; sleep 60; done' >> /opt/datcapital-stock/logs/day_market_index.log 2>&1 &
nohup bash -lc 'cd /opt/datcapital-stock/backend && source .venv/bin/activate && while true; do python -m scripts.sync_market_ranking_snapshot; sleep 180; done' >> /opt/datcapital-stock/logs/day_market_ranking.log 2>&1 &

wait
