from __future__ import annotations

import argparse
import asyncio
import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
PYTHON = sys.executable


@dataclass
class WorkerJob:
    name: str
    command: list[str]
    interval_seconds: int
    run_immediately: bool = True
    timeout_seconds: int = 300
    last_run_at: float = 0.0
    running: bool = False


STOP_REQUESTED = False


def _now_label() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _handle_stop(signum, frame):
    global STOP_REQUESTED
    STOP_REQUESTED = True
    print(f"\n[{_now_label()}] Stop requested, waiting current jobs to finish...")


def _build_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT_DIR)
    env.setdefault("APP_ENV", "dev")
    return env


def _run_job(job: WorkerJob) -> None:
    started = time.time()
    job.running = True
    job.last_run_at = started

    print(f"\n[{_now_label()}] ▶ {job.name}")
    print(" ".join(job.command))

    try:
        completed = subprocess.run(
            job.command,
            cwd=ROOT_DIR,
            env=_build_env(),
            text=True,
            capture_output=True,
            timeout=job.timeout_seconds,
        )

        duration = time.time() - started

        if completed.stdout.strip():
            print(completed.stdout.rstrip())

        if completed.stderr.strip():
            print(completed.stderr.rstrip())

        if completed.returncode == 0:
            print(f"[{_now_label()}] ✅ {job.name} done in {duration:.1f}s")
        else:
            print(
                f"[{_now_label()}] ❌ {job.name} failed "
                f"exit={completed.returncode} in {duration:.1f}s"
            )

    except subprocess.TimeoutExpired as exc:
        print(f"[{_now_label()}] ⏱ {job.name} timeout after {job.timeout_seconds}s")

        if exc.stdout:
            print(exc.stdout)

        if exc.stderr:
            print(exc.stderr)

    except Exception as exc:
        print(f"[{_now_label()}] ❌ {job.name} error: {exc}")

    finally:
        job.running = False


async def _job_loop(job: WorkerJob) -> None:
    if not job.run_immediately:
        job.last_run_at = time.time()

    while not STOP_REQUESTED:
        now = time.time()
        due = job.run_immediately and job.last_run_at == 0.0

        if not due:
            due = now - job.last_run_at >= job.interval_seconds

        if due and not job.running:
            await asyncio.to_thread(_run_job, job)

        await asyncio.sleep(1)


async def main() -> None:
    parser = argparse.ArgumentParser(description="Datcap local dev worker runner")

    parser.add_argument("--user-id", required=True)

    parser.add_argument("--quote-watchlist-interval", type=int, default=10)
    parser.add_argument("--signal-watchlist-interval", type=int, default=60)
    parser.add_argument("--index-interval", type=int, default=10)
    parser.add_argument("--top-movers-interval", type=int, default=60)
    parser.add_argument("--news-interval", type=int, default=900)
    parser.add_argument("--all-market-quote-interval", type=int, default=60)
    parser.add_argument("--all-market-signal-interval", type=int, default=600)
    parser.add_argument("--hot-signal-interval", type=int, default=900)

    parser.add_argument("--all-market-limit", type=int, default=200)
    parser.add_argument("--all-market-batch-size", type=int, default=20)
    parser.add_argument("--all-market-signal-limit", type=int, default=100)
    parser.add_argument("--hot-signal-limit", type=int, default=100)

    parser.add_argument("--disable-watchlist-quote", action="store_true")
    parser.add_argument("--disable-watchlist-signal", action="store_true")
    parser.add_argument("--disable-index", action="store_true")
    parser.add_argument("--disable-top-movers", action="store_true")
    parser.add_argument("--disable-news", action="store_true")
    parser.add_argument("--disable-all-market-quote", action="store_true")
    parser.add_argument("--disable-all-market-signal", action="store_true")
    parser.add_argument("--disable-hot-signal", action="store_true")

    args = parser.parse_args()

    jobs: list[WorkerJob] = []

    if not args.disable_watchlist_quote:
        jobs.append(
            WorkerJob(
                name="watchlist quotes → Redis",
                command=[
                    PYTHON,
                    "scripts/sync_watchlist_quotes_to_redis.py",
                    "--user-id",
                    args.user_id,
                    "--ttl",
                    "300",
                ],
                interval_seconds=args.quote_watchlist_interval,
                timeout_seconds=180,
            )
        )

    if not args.disable_watchlist_signal:
        jobs.append(
            WorkerJob(
                name="watchlist signals → Redis",
                command=[
                    PYTHON,
                    "scripts/sync_watchlist_signals_to_redis.py",
                    "--user-id",
                    args.user_id,
                    "--mode",
                    "mid",
                    "--timeframe",
                    "D",
                    "--ttl",
                    "300",
                ],
                interval_seconds=args.signal_watchlist_interval,
                timeout_seconds=300,
            )
        )

    if not args.disable_all_market_signal:
        jobs.append(
            WorkerJob(
                name="all-market signals → Redis",
                command=[
                    PYTHON,
                    "scripts/sync_all_market_signals_to_redis.py",
                    "--universe",
                    "redis_quotes",
                    "--limit",
                    str(args.all_market_signal_limit),
                    "--mode",
                    "mid",
                    "--timeframe",
                    "D",
                    "--ttl",
                    "1800",
                ],
                interval_seconds=args.all_market_signal_interval,
                timeout_seconds=1800,
            )
        )

    if not args.disable_hot_signal:
        jobs.append(
            WorkerJob(
                name="hot signals → PostgreSQL",
                command=[
                    PYTHON,
                    "scripts/sync_hot_signals.py",
                    "--limit",
                    str(args.hot_signal_limit),
                ],
                interval_seconds=args.hot_signal_interval,
                timeout_seconds=1800,
            )
        )

    if not args.disable_index:
        jobs.append(
            WorkerJob(
                name="market indices → Redis",
                command=[
                    PYTHON,
                    "scripts/sync_market_indices_to_redis.py",
                    "--ttl",
                    "300",
                ],
                interval_seconds=args.index_interval,
                timeout_seconds=120,
            )
        )

    if not args.disable_top_movers:
        jobs.append(
            WorkerJob(
                name="top movers → Redis",
                command=[
                    PYTHON,
                    "scripts/sync_dashboard_top_movers_to_redis.py",
                    "--indices",
                    "VNINDEX,HNX,UPCOM",
                    "--limit",
                    "20",
                    "--ttl",
                    "300",
                ],
                interval_seconds=args.top_movers_interval,
                timeout_seconds=300,
            )
        )

    if not args.disable_news:
        jobs.append(
            WorkerJob(
                name="latest news → PostgreSQL",
                command=[
                    PYTHON,
                    "scripts/sync_latest_articles_to_postgres.py",
                    "--per-source",
                    "30",
                ],
                interval_seconds=args.news_interval,
                timeout_seconds=300,
            )
        )

    if not args.disable_all_market_quote:
        command = [
            PYTHON,
            "scripts/sync_all_market_quotes_to_redis.py",
            "--batch-size",
            str(args.all_market_batch_size),
            "--ttl",
            "300",
        ]

        if args.all_market_limit > 0:
            command.extend(["--limit", str(args.all_market_limit)])

        jobs.append(
            WorkerJob(
                name="all-market quotes → Redis",
                command=command,
                interval_seconds=args.all_market_quote_interval,
                timeout_seconds=600,
            )
        )

    if not jobs:
        print("No jobs enabled")
        return

    print("Datcap dev worker runner")
    print(f"Root: {ROOT_DIR}")
    print(f"Python: {PYTHON}")
    print(f"User ID: {args.user_id}")
    print("\nJobs:")

    for job in jobs:
        print(f"- {job.name}: every {job.interval_seconds}s")

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    tasks = [asyncio.create_task(_job_loop(job)) for job in jobs]

    try:
        while not STOP_REQUESTED:
            await asyncio.sleep(1)
    finally:
        for task in tasks:
            task.cancel()

        await asyncio.gather(*tasks, return_exceptions=True)

        print(f"[{_now_label()}] Dev worker stopped")


if __name__ == "__main__":
    asyncio.run(main())