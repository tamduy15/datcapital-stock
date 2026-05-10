"use client";

import { useEffect, useRef, useState } from "react";
import { MarketInsightPanel } from "@/components/dashboard/market-insight-panel";
import { getMarketInsight } from "@/lib/api/dashboard-api";
import type { MarketInsightResponse } from "@/types/dashboard";

const MARKET_INSIGHT_REFRESH_MS = 15000;

export function MarketInsightSectionClient({
  initialData,
}: {
  initialData?: MarketInsightResponse;
}) {
  const [data, setData] = useState<MarketInsightResponse | null>(initialData ?? null);
  const [loading, setLoading] = useState(!initialData);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const mountedRef = useRef(true);
  const requestInFlightRef = useRef(false);

  async function loadInsight(options?: { silent?: boolean }) {
    const silent = options?.silent ?? false;

    if (requestInFlightRef.current) return;
    requestInFlightRef.current = true;

    try {
      if (!silent) {
        setLoading(true);
      } else {
        setRefreshing(true);
      }

      const next = await getMarketInsight();

      if (!mountedRef.current) return;

      setData(next);
      setError(null);
    } catch (err) {
      if (!mountedRef.current) return;

      const message =
        err instanceof Error ? err.message : "Không tải được nhận định thị trường";

      if (!data) {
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

    if (!initialData) {
      loadInsight();
    }

    const intervalId = window.setInterval(() => {
      if (document.hidden) return;
      loadInsight({ silent: true });
    }, MARKET_INSIGHT_REFRESH_MS);

    return () => {
      mountedRef.current = false;
      window.clearInterval(intervalId);
    };
  }, []);

  if (loading && !data) {
    return (
      <section className="liquid-glass rounded-[24px] p-4 md:p-5">
        <div className="text-sm text-slate-300">
          Đang tải nhận định thị trường...
        </div>
      </section>
    );
  }

  if (!data) {
    return (
      <section className="liquid-glass rounded-[24px] p-4 md:p-5">
        <div className="text-sm text-amber-300">
          {error ?? "Chưa có dữ liệu nhận định thị trường."}
        </div>
      </section>
    );
  }

  return (
    <div className="space-y-3">
      {error ? (
        <div className="liquid-glass rounded-[18px] px-4 py-3 text-sm text-amber-300">
          {error}
        </div>
      ) : null}

      <MarketInsightPanel insight={data} />
    </div>
  );
}