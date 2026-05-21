#!/usr/bin/env bash
set -euo pipefail

cd ~/projects/datcapital-stock/backend
source .venv/bin/activate

export PYTHONPATH=.

run_if_exists() {
  local file="$1"
  shift || true

  if [ -f "$file" ]; then
    echo "== Run $file $* =="
    python "$file" "$@" || {
      echo "WARN: $file failed"
      return 0
    }
  else
    echo "SKIP: $file not found"
  fi
}

echo "== Static content/news sync =="

echo "== Ensure static schemas =="
run_if_exists scripts/ensure_static_company_schema.py
run_if_exists scripts/ensure_company_detail_cache_schema.py
run_if_exists scripts/fix_company_detail_cache_constraints.py

echo "== Company master/profile/events/news cache =="
run_if_exists scripts/sync_company_master_from_vnstock.py
run_if_exists scripts/sync_company_detail_cache_from_vnstock.py
run_if_exists scripts/repair_company_metadata_from_vnstock.py
run_if_exists scripts/backfill_company_exchange_from_redis_quotes.py

echo "== Market/news articles =="
run_if_exists scripts/sync_latest_articles_to_postgres.py
run_if_exists scripts/sync_recent_articles.py
run_if_exists scripts/enrich_news_images.py
run_if_exists scripts/cleanup_article_summaries.py

echo "== Static content/news sync done =="
