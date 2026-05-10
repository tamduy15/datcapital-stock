"use client";

import { useEffect, useRef, useState } from "react";
import { TopMoversPreview } from "@/components/dashboard/top-movers-preview";
import { getTopMovers } from "@/lib/api/dashboard-api";
import type { TopMoversResponse } from "@/types/dashboard";

const TOP_MOVERS_REFRESH_MS = 10000;

const EMPTY_TOP_MOVERS: TopMoversResponse = {
  index: "VNINDEX",
  limit: 4,
  gainers: [],
  losers: [],
  top_value: [],
  top_volume: [],
};

export function HomeTopMoversSection({
  initialData,
}: {
  initialData?: TopMoversResponse;
}) {
  const [data, setData] = useState<TopMoversResponse>(
    initialData ?? EMPTY_TOP_MOVERS
  );
  const [loading, setLoading] = useState(!initialData);
  const [refreshing, setRefreshing] = useState(false);

  const mountedRef = useRef(true);
  const requestInFlightRef = useRef(false);

  async function loadTopMovers(options?: { silent?: boolean }) {
    const silent = options?.silent ?? false;

    if (requestInFlightRef.current) return;
    requestInFlightRef.current = true;

    try {
      if (!silent) {
        setLoading(true);
      } else {
        setRefreshing(true);
      }

      const next = await getTopMovers("VNINDEX", 4);

      if (!mountedRef.current) return;
      setData(next);
    } catch (error) {
      console.error("Failed to refresh top movers", error);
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
      loadTopMovers();
    }

    const intervalId = window.setInterval(() => {
      if (document.hidden) return;
      loadTopMovers({ silent: true });
    }, TOP_MOVERS_REFRESH_MS);

    return () => {
      mountedRef.current = false;
      window.clearInterval(intervalId);
    };
  }, []);

  return (
    <div className="liquid-glass rounded-[24px] p-4 md:p-5">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h3 className="text-lg font-semibold text-white md:text-xl">
            Cổ phiếu tâm điểm
          </h3>
          <p className="mt-1 text-sm soft-text">
            Top các mã cổ phiếu dẫn đầu đà tăng/giảm mới nhất.
          </p>
        </div>
      </div>

      <div className="mt-4">
        {loading && !data.gainers.length && !data.losers.length ? (
          <div className="rounded-[18px] bg-white/[0.04] px-4 py-4 text-sm text-slate-300">
            Đang tải cổ phiếu tâm điểm...
          </div>
        ) : (
          <TopMoversPreview gainers={data.gainers} losers={data.losers} />
        )}
      </div>
    </div>
  );
}