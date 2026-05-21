#!/usr/bin/env bash
set -e

echo "=== dashboard overview ==="
curl -s --max-time 60 "http://127.0.0.1:8000/api/v1/dashboard/overview" | python -m json.tool

echo
echo "=== dashboard market-insight ==="
curl -s --max-time 60 "http://127.0.0.1:8000/api/v1/dashboard/market-insight" | python -m json.tool

echo
echo "=== dashboard top-movers ==="
curl -s --max-time 60 "http://127.0.0.1:8000/api/v1/dashboard/top-movers?index=VNINDEX&limit=10" | python -m json.tool

echo
echo "=== recent articles ==="
curl -s --max-time 60 "http://127.0.0.1:8000/api/v1/dashboard/recent-articles?limit=6" | python -m json.tool

echo
echo "=== screener ==="
curl -s --max-time 60 "http://127.0.0.1:8000/api/v1/screener?ma_rule=price_above_ma20&sort_by=change_pct_desc&limit=5" | python -m json.tool

echo
echo "=== stock search VN30F ==="
curl -s --max-time 60 "http://127.0.0.1:8000/api/v1/stocks/search?q=VN30F&limit=12" | python -m json.tool

echo
echo "=== stock detail FPT ==="
curl -s --max-time 60 "http://127.0.0.1:8000/api/v1/stocks/FPT" | python -m json.tool

echo
echo "=== stock chart FPT ==="
curl -s --max-time 60 "http://127.0.0.1:8000/api/v1/stocks/FPT/chart?mode=mid&timeframe=D" | python -m json.tool

echo
echo "=== index chart VNINDEX ==="
curl -s --max-time 60 "http://127.0.0.1:8000/api/v1/stocks/VNINDEX/chart?mode=mid&timeframe=D" | python -m json.tool

echo
echo "=== future chart VN30F2M ==="
curl -s --max-time 60 "http://127.0.0.1:8000/api/v1/stocks/VN30F2M/chart?mode=mid&timeframe=D" | python -m json.tool
