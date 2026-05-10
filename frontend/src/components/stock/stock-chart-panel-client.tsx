"use client";

import { useEffect, useRef, useState } from "react";
import { StockChartPanel } from "@/components/stock/stock-chart-panel";
import { getStockChart } from "@/lib/api/stock-chart-api";
import type { StockChartResponse } from "@/types/stock-chart";

const STOCK_CHART_REFRESH_MS = 5000;

export function StockChartPanelClient({
  symbol,
  initialData,
}: {
  symbol: string;
  initialData: StockChartResponse;
}) {
  const [mode, setMode] = useState<"short" | "mid">(
    initialData.mode === "short" ? "short" : "mid"
  );
  const [timeframe, setTimeframe] = useState<"D" | "W" | "M">(
    initialData.timeframe === "W"
      ? "W"
      : initialData.timeframe === "M"
        ? "M"
        : "D"
  );
  const [chartData, setChartData] = useState<StockChartResponse>(initialData);
  const [isLoading, setIsLoading] = useState(false);

  const mountedRef = useRef(true);
  const requestInFlightRef = useRef(false);

  async function loadChart(options?: { silent?: boolean }) {
    const silent = options?.silent ?? false;

    if (requestInFlightRef.current) return;
    requestInFlightRef.current = true;

    try {
      if (!silent) {
        setIsLoading(true);
      }

      const next = await getStockChart(symbol, mode, timeframe);

      if (!mountedRef.current) return;
      setChartData(next);
    } catch (error) {
      console.error("Failed to load stock chart", error);
    } finally {
      requestInFlightRef.current = false;

      if (!mountedRef.current) return;
      if (!silent) {
        setIsLoading(false);
      }
    }
  }

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    setChartData(initialData);
  }, [initialData]);

  useEffect(() => {
    loadChart();

    const intervalId = window.setInterval(() => {
      if (document.hidden) return;
      loadChart({ silent: true });
    }, STOCK_CHART_REFRESH_MS);

    return () => {
      window.clearInterval(intervalId);
    };
  }, [symbol, mode, timeframe]);

  return (
    <StockChartPanel
      chartData={chartData}
      selectedMode={mode}
      selectedTimeframe={timeframe}
      onChangeMode={setMode}
      onChangeTimeframe={setTimeframe}
      isLoading={isLoading}
    />
  );
}