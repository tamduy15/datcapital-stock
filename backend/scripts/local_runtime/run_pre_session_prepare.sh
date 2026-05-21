#!/usr/bin/env bash
set -euo pipefail

cd ~/projects/datcapital-stock/backend
source .venv/bin/activate

export PYTHONPATH=.

echo "== Pre-session prepare =="

python scripts/ensure_signal_runtime_schema.py
python scripts/ensure_static_company_schema.py || true
python scripts/ensure_company_detail_cache_schema.py || true

python scripts/build_runtime_universe.py \
  --screener-limit 1200 \
  --priority-liquid-limit 120 \
  --top-mover-limit 120 \
  --recent-signal-limit 300

python scripts/snapshot_market_quotes_from_vnstock.py \
  --quote-ttl 129600 \
  --snapshot-ttl 129600

python scripts/cleanup_notifications.py \
  --runtime-days 7 \
  --read-days 3 \
  --keep-latest-per-user 200 || true

echo "== Runtime counts =="
python - <<'PY'
from pathlib import Path

for name in ["priority_symbols", "realtime_symbols", "ohlc_symbols", "index_symbols"]:
    path = Path(f"storage/runtime/{name}.txt")
    text = path.read_text(encoding="utf-8").strip() if path.exists() else ""
    symbols = [s for s in text.split(",") if s]
    print(name, len(symbols), ",".join(symbols[:30]))
PY

echo "== Pre-session prepare done =="
