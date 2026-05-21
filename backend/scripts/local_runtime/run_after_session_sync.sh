#!/usr/bin/env bash
set -euo pipefail

cd ~/projects/datcapital-stock/backend
source .venv/bin/activate

export PYTHONPATH=.

echo "== After-session sync =="

bash scripts/local_runtime/stop_intraday_runtime.sh || true

python scripts/ensure_signal_runtime_schema.py
python scripts/ensure_static_company_schema.py || true
python scripts/ensure_company_detail_cache_schema.py || true

python scripts/snapshot_market_quotes_from_vnstock.py \
  --quote-ttl 129600 \
  --snapshot-ttl 129600

python scripts/build_runtime_universe.py \
  --screener-limit 1200 \
  --priority-liquid-limit 120 \
  --top-mover-limit 120 \
  --recent-signal-limit 300

bash scripts/local_runtime/run_static_content_sync.sh || true

python scripts/cleanup_notifications.py \
  --runtime-days 7 \
  --read-days 3 \
  --keep-latest-per-user 200 || true

echo "== After-session sync done =="
