"use client";

import { useEffect, useRef, useState } from "react";
import { WatchlistSummary } from "@/components/dashboard/watchlist-summary";
import { WatchlistTable } from "@/components/dashboard/watchlist-table";
import { getDashboardWatchlist } from "@/lib/api/dashboard-api";
import type { DashboardWatchlistResponse } from "@/types/dashboard";
import { handleExpiredSession, isAuthExpiredMessage } from "@/lib/auth-session";

const WATCHLIST_REFRESH_MS = 5000;

export function DashboardWatchlistSection() {
  const [data, setData] = useState<DashboardWatchlistResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const mountedRef = useRef(true);
  const requestInFlightRef = useRef(false);

  async function loadData(options?: { silent?: boolean }) {
    const silent = options?.silent ?? false;

    if (requestInFlightRef.current) return;
    requestInFlightRef.current = true;

    try {
      if (!silent) {
        setLoading(true);
      } else {
        setRefreshing(true);
      }

      if (!silent) {
        setError(null);
      }

      const result = await getDashboardWatchlist();

      if (!mountedRef.current) return;
      setData(result);
      setError(null);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Không tải được watchlist";

      if (message === "AUTH_REQUIRED" || isAuthExpiredMessage(message)) {
        handleExpiredSession("/dashboard", message);
        return;
      }

      if (!mountedRef.current) return;

      if (!silent) {
        setError(message);
      }
    } finally {
      requestInFlightRef.current = false;

      if (!mountedRef.current) return;

      if (!silent) {
        setLoading(false);
      } else {
        setRefreshing(false);
      }
    }
  }

  useEffect(() => {
    mountedRef.current = true;
    loadData();

    const intervalId = window.setInterval(() => {
      if (document.hidden) return;
      loadData({ silent: true });
    }, WATCHLIST_REFRESH_MS);

    return () => {
      mountedRef.current = false;
      window.clearInterval(intervalId);
    };
  }, []);

  async function handleRowRemoved() {
    await loadData({ silent: true });
  }

  return (
    <>
      <section className="space-y-3">
        <div className="flex items-end justify-between gap-4">
          <div>
            <h2 className="text-xl font-semibold text-white">
              Tổng quan watchlist
            </h2>
            <p className="mt-1 text-sm soft-text">
              Theo dõi nhanh số lượng mã và trạng thái tín hiệu hiện tại.
            </p>
          </div>
        </div>

        {loading ? (
          <div className="liquid-glass rounded-[22px] p-4 text-sm text-slate-300">
            Đang tải watchlist...
          </div>
        ) : error ? (
          <div className="liquid-glass rounded-[22px] p-4 text-sm text-rose-300">
            {error}
          </div>
        ) : data ? (
          <WatchlistSummary
            total={data.summary.total}
            buy={data.summary.buy}
            hold={data.summary.hold}
            sell={data.summary.sell}
            failed={data.summary.failed ?? 0}
          />
        ) : null}
      </section>

      <section className="liquid-glass rounded-[24px] p-4 md:p-5">
        <div className="flex flex-col gap-2 md:flex-row md:items-end md:justify-between">
          <div>
            <h2 className="text-xl font-semibold text-white">
              Chi tiết watchlist
            </h2>
            <p className="mt-1 text-sm soft-text">
              Bảng theo dõi mã hiện tại, gồm tín hiệu, khuyến nghị, target và
              stoploss.
            </p>
          </div>

          {data?.items?.length ? (
            <div className="text-xs text-slate-400">
              {data.items.length} mã
            </div>
          ) : null}
        </div>

        <div className="mt-5">
          {loading ? (
            <div className="rounded-[20px] bg-white/[0.04] px-4 py-4 text-sm text-slate-300">
              Đang tải dữ liệu watchlist...
            </div>
          ) : error ? (
            <div className="rounded-[20px] bg-rose-400/10 px-4 py-4 text-sm text-rose-300">
              {error}
            </div>
          ) : data ? (
            <WatchlistTable rows={data.items} onRemoved={handleRowRemoved} />
          ) : null}
        </div>
      </section>
    </>
  );
}