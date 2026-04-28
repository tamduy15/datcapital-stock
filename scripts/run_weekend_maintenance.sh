#!/usr/bin/env bash
set -e

cd /opt/datcapital-stock/backend
source .venv/bin/activate

python -m scripts.sync_company_master_data >> /opt/datcapital-stock/logs/weekend_company_master.log 2>&1
python -m scripts.build_screener_snapshot --full >> /opt/datcapital-stock/logs/weekend_build_screener.log 2>&1
python -m scripts.sync_market_index_snapshot >> /opt/datcapital-stock/logs/weekend_market_index.log 2>&1
python -m scripts.sync_market_ranking_snapshot >> /opt/datcapital-stock/logs/weekend_market_ranking.log 2>&1
python -m scripts.sync_watchlist_notifications >> /opt/datcapital-stock/logs/weekend_watchlist_notifications.log 2>&1
python -m scripts.sync_market_notifications >> /opt/datcapital-stock/logs/weekend_market_notifications.log 2>&1
python -m scripts.sync_account_expiry_notifications >> /opt/datcapital-stock/logs/weekend_account_expiry.log 2>&1
