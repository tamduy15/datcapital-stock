"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  clearStockLoadingSymbol,
  getStockLoadingSymbol,
} from "@/lib/stock-route-loading";
import { Loader2 } from "lucide-react";
import { StockChartPanelClient } from "@/components/stock/stock-chart-panel-client";
import { StockDetailTabs } from "@/components/stock/stock-detail-tabs";
import { StockHeader } from "@/components/stock/stock-header";
import { getStockDetail } from "@/lib/api/stock-api";
import { getStockChart } from "@/lib/api/stock-chart-api";
import { getStockAnalysis } from "@/lib/api/stock-analysis-api";
import { formatIndex, formatPercent, formatSignedNumber } from "@/lib/format/number";
import type { StockDetailResponse } from "@/types/stock-detail";
import type { StockChartResponse } from "@/types/stock-chart";

type StockAnalysisResponse = Awaited<ReturnType<typeof getStockAnalysis>>;

export function StockDetailClientPage({
  symbol,
}: {
  symbol: string;
}) {
  const [detail, setDetail] = useState<StockDetailResponse | null>(null);
  const [chartData, setChartData] = useState<StockChartResponse | null>(null);
  const [analysis, setAnalysis] = useState<StockAnalysisResponse | null>(null);
  const [loadingSymbol, setLoadingSymbol] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const mountedRef = useRef(true);
  const requestInFlightRef = useRef(false);

  useEffect(() => {
    const pending = getStockLoadingSymbol();
    if (pending && pending.toUpperCase() === symbol.toUpperCase()) {
      setLoadingSymbol(pending.toUpperCase());
    }
  }, [symbol]);

  async function loadInitialData() {
    if (requestInFlightRef.current) return;
    requestInFlightRef.current = true;

    try {
      setLoading(true);

      const [nextDetail, nextChart, nextAnalysis] = await Promise.all([
        getStockDetail(symbol),
        getStockChart(symbol, "mid", "D"),
        getStockAnalysis(symbol, "mid", "D"),
      ]);

      if (!mountedRef.current) return;

      setDetail(nextDetail);
      setChartData(nextChart);
      setAnalysis(nextAnalysis);
      setError(null);
      setLoadingSymbol(null);
      clearStockLoadingSymbol();
    } catch (err) {
      if (!mountedRef.current) return;
      const message =
        err instanceof Error ? err.message : "Không tải được dữ liệu cổ phiếu";
      setError(message);
    } finally {
      requestInFlightRef.current = false;
      if (!mountedRef.current) return;
      setLoading(false);
    }
  }

  async function refreshDetailOnly() {
    if (requestInFlightRef.current) return;
    requestInFlightRef.current = true;

    try {
      const nextDetail = await getStockDetail(symbol);

      if (!mountedRef.current) return;
      setDetail(nextDetail);
    } catch {
      // refresh nền thì bỏ qua lỗi để tránh làm UI nhảy
    } finally {
      requestInFlightRef.current = false;
    }
  }

  useEffect(() => {
    mountedRef.current = true;
    loadInitialData();

    const intervalId = window.setInterval(() => {
      if (document.hidden) return;
      refreshDetailOnly();
    }, 15000);

    return () => {
      mountedRef.current = false;
      window.clearInterval(intervalId);
    };
  }, [symbol]);

  if (loading && (!detail || !chartData || !analysis)) {
    return (
      <div className="fixed inset-0 z-[140] flex items-center justify-center bg-black/35 backdrop-blur-sm">
        <div className="liquid-glass flex items-center gap-3 rounded-[22px] px-5 py-4 text-white">
          <Loader2 className="h-5 w-5 animate-spin" />
          Đang phân tích mã {loadingSymbol || symbol}...
        </div>
      </div>
    );
  }

  if (error || !detail?.header?.symbol || !chartData || !analysis) {
    return <InvalidStockCard symbol={symbol} message={error} />;
  }

  return (
    <div className="space-y-4">
      <StockHeader
        symbol={detail.header.symbol}
        companyName={detail.header.company_name ?? "Chưa có tên doanh nghiệp"}
        industry={detail.header.industry ?? "Chưa rõ ngành"}
        exchange={detail.header.exchange ?? "Chưa rõ sàn"}
        price={formatIndex(detail.header.price)}
        changeValue={formatSignedNumber(detail.header.change_value)}
        changePct={formatPercent(detail.header.change_pct)}
        signal={detail.header.signal}
        action={detail.header.action ?? "Đang cập nhật"}
        targetLabel={detail.header.target_label ?? "Target gần"}
        target={detail.header.target != null ? formatIndex(detail.header.target) : "Chưa có"}
        stoploss={detail.header.stoploss != null ? formatIndex(detail.header.stoploss) : "Chưa có"}
      />

      <section className="grid grid-cols-1 gap-4 xl:h-[calc(100vh-250px)] xl:grid-cols-[1.08fr_0.92fr] xl:overflow-hidden">
        <div className="min-h-0">
          <StockChartPanelClient symbol={detail.header.symbol} initialData={chartData} />
        </div>

        <div className="min-h-0">
          <StockDetailTabs
            company={detail.company}
            companyNews={detail.company_news}
            companyEvents={detail.company_events}
            analysis={analysis}
          />
        </div>
      </section>
    </div>
  );
}

function InvalidStockCard({
  symbol,
  message,
}: {
  symbol: string;
  message?: string | null;
}) {
  return (
    <section className="mx-auto max-w-3xl">
      <div className="liquid-glass rounded-[24px] p-6 text-center">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-rose-400/12 text-rose-300">
          !
        </div>

        <h1 className="mt-4 text-xl font-semibold text-white">
          Mã không tồn tại hoặc chưa có dữ liệu
        </h1>

        <p className="mt-3 text-sm leading-7 text-slate-400">
          {message
            ? message
            : symbol
              ? `Hệ thống chưa thể tải dữ liệu cho mã ${symbol}.`
              : "Mã bạn nhập chưa hợp lệ."}
        </p>

        <div className="mt-5 flex flex-col justify-center gap-3 sm:flex-row">
          <Link
            href="/"
            className="inline-flex h-11 items-center justify-center rounded-full bg-emerald-400 px-5 text-sm font-semibold text-slate-950 transition hover:bg-emerald-300"
          >
            Quay lại tìm kiếm
          </Link>

          <Link
            href="/screener"
            className="inline-flex h-11 items-center justify-center rounded-full bg-white/[0.06] px-5 text-sm font-medium text-slate-200 transition hover:bg-white/[0.08]"
          >
            Mở Screener
          </Link>
        </div>
      </div>
    </section>
  );
}