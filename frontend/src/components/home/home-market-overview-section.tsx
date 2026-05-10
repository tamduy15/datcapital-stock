"use client";

import { useEffect, useRef, useState } from "react";
import { MarketIndexCard } from "@/components/dashboard/market-index-card";
import { getDashboardOverview } from "@/lib/api/dashboard-api";
import type { DashboardOverviewResponse } from "@/types/dashboard";

const OVERVIEW_REFRESH_MS = 5000;

const EMPTY_OVERVIEW: DashboardOverviewResponse = {
  indices: [],
  top_gainers: [],
  top_losers: [],
  top_value: [],
  top_volume: [],
  foreign_buy: [],
  foreign_sell: [],
  block_trades: [],
  market_news: [],
  events: [],
};

export function HomeMarketOverviewSection({
  initialData,
}: {
  initialData?: DashboardOverviewResponse;
}) {
  const [data, setData] = useState<DashboardOverviewResponse>(
    initialData ?? EMPTY_OVERVIEW
  );
  const [loading, setLoading] = useState(!initialData);
  const [refreshing, setRefreshing] = useState(false);

  const mountedRef = useRef(true);
  const requestInFlightRef = useRef(false);

  async function loadOverview(options?: { silent?: boolean }) {
    const silent = options?.silent ?? false;

    if (requestInFlightRef.current) return;
    requestInFlightRef.current = true;

    try {
      if (!silent) {
        setLoading(true);
      } else {
        setRefreshing(true);
      }

      const next = await getDashboardOverview();

      if (!mountedRef.current) return;
      setData(next);
    } catch (error) {
      console.error("Failed to refresh dashboard overview", error);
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

    if (!initialData) {
      loadOverview();
    }

    const intervalId = window.setInterval(() => {
      if (document.hidden) return;
      loadOverview({ silent: true });
    }, OVERVIEW_REFRESH_MS);

    return () => {
      mountedRef.current = false;
      window.clearInterval(intervalId);
    };
  }, []);

  return (
    <section className="space-y-3">
      <div className="flex items-end justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-white md:text-2xl">
            Toàn cảnh thị trường
          </h2>
          <p className="mt-1 text-sm soft-text">
            Theo dõi tổng thể bức tranh thị trường qua các chỉ số đại diện quan trọng nhất.
          </p>
        </div>

      </div>

      {loading && !data.indices.length ? (
        <div className="liquid-glass rounded-[22px] p-4 text-sm text-slate-300">
          Đang tải chỉ số thị trường...
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 2xl:grid-cols-4">
          {data.indices.map((item) => (
            <MarketIndexCard key={item.symbol} item={item} />
          ))}
        </div>
      )}
    </section>
  );
}