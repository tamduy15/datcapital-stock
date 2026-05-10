"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Loader2 } from "lucide-react";
import { getScreener, getScreenerMeta } from "@/lib/api/screener-api";
import { formatIndex, formatPercent } from "@/lib/format/number";
import type { ScreenerResponse } from "@/types/screener";
import { WatchlistToggleButton } from "@/components/watchlist/watchlist-toggle-button";
import { GlassSelect } from "@/components/ui/glass-select";
import { setStockLoadingSymbol } from "@/lib/stock-route-loading";

type TabKey = "base" | "system" | "technical";

type FormState = {
  mode: string;
  timeframe: string;
  signal: string;
  signalCode: string;
  exchange: string;
  industry: string;
  holding: string;
  keyword: string;
  lookback: string;
  systemSide: string;
  priceRule: string;
  volumeRule: string;
  maRule: string;
  macdRule: string;
  bbRule: string;
  rsiRule: string;
  psarRule: string;
  ichimokuRule: string;
  sortBy: string;
};

type ScreenerMetaState = {
  industries: string[];
  exchanges: string[];
  available_modes: string[];
  available_timeframes: string[];
};

const DEFAULT_FORM: FormState = {
  mode: "mid",
  timeframe: "D",
  signal: "",
  signalCode: "",
  exchange: "",
  industry: "",
  holding: "",
  keyword: "",
  lookback: "20",
  systemSide: "",
  priceRule: "",
  volumeRule: "",
  maRule: "",
  macdRule: "",
  bbRule: "",
  rsiRule: "",
  psarRule: "",
  ichimokuRule: "",
  sortBy: "recent_signal",
};

const FALLBACK_META: ScreenerMetaState = {
  industries: [],
  exchanges: ["HSX", "HNX", "UPCOM"],
  available_modes: ["mid", "short"],
  available_timeframes: ["D", "W", "M"],
};

const SCREENER_REFRESH_MS = 5000;

export function ScreenerWorkspace() {
  const [activeTab, setActiveTab] = useState<TabKey>("base");
  const [form, setForm] = useState<FormState>(DEFAULT_FORM);
  const [data, setData] = useState<ScreenerResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [metaLoading, setMetaLoading] = useState(true);
  const [hasSearched, setHasSearched] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [meta, setMeta] = useState<ScreenerMetaState>(FALLBACK_META);

  const mountedRef = useRef(true);
  const requestInFlightRef = useRef(false);

  const industries = meta.industries;
  const exchanges = meta.exchanges;
  const availableModes = meta.available_modes.length ? meta.available_modes : ["mid", "short"];
  const availableTimeframes = meta.available_timeframes.length
    ? meta.available_timeframes
    : ["D", "W", "M"];

  const activeChips = useMemo(() => {
    return [
      form.exchange ? `Sàn: ${form.exchange}` : null,
      form.industry ? `Ngành: ${form.industry}` : null,
      form.systemSide ? `Hệ thống: ${labelOf(form.systemSide)}` : null,
      form.signal ? `Signal: ${form.signal}` : null,
      form.signalCode ? `Signal code: ${form.signalCode}` : null,
      form.holding ? `Vị thế: ${form.holding === "true" ? "Đang giữ" : "Chưa giữ"}` : null,
      form.priceRule ? `Giá: ${labelOf(form.priceRule)}` : null,
      form.volumeRule ? `Khối lượng: ${labelOf(form.volumeRule)}` : null,
      form.maRule ? `MA: ${labelOf(form.maRule)}` : null,
      form.macdRule ? `MACD: ${labelOf(form.macdRule)}` : null,
      form.bbRule ? `Bollinger: ${labelOf(form.bbRule)}` : null,
      form.rsiRule ? `RSI: ${labelOf(form.rsiRule)}` : null,
      form.psarRule ? `PSAR: ${labelOf(form.psarRule)}` : null,
      form.ichimokuRule ? `Ichimoku: ${labelOf(form.ichimokuRule)}` : null,
      form.sortBy ? `Sắp xếp: ${labelOf(form.sortBy)}` : null,
    ].filter(Boolean) as string[];
  }, [form]);

  function updateField<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  useEffect(() => {
    mountedRef.current = true;

    async function loadMeta() {
      setMetaLoading(true);

      try {
        const result = await getScreenerMeta();
        if (!mountedRef.current) return;

        setMeta({
          industries: result.industries ?? [],
          exchanges: result.exchanges ?? ["HSX", "HNX", "UPCOM"],
          available_modes: result.available_modes ?? ["mid", "short"],
          available_timeframes: result.available_timeframes ?? ["D", "W", "M"],
        });
      } catch {
        if (!mountedRef.current) return;
        setMeta(FALLBACK_META);
      } finally {
        if (mountedRef.current) {
          setMetaLoading(false);
        }
      }
    }

    loadMeta();

    return () => {
      mountedRef.current = false;
    };
  }, []);

  async function loadScreener(options?: { silent?: boolean }) {
    const silent = options?.silent ?? false;

    if (requestInFlightRef.current) return;
    requestInFlightRef.current = true;

    try {
      if (!silent) {
        setLoading(true);
      }

      const result = await getScreener({
        mode: form.mode,
        timeframe: form.timeframe,
        signal: form.signal || undefined,
        signal_code: form.signalCode || undefined,
        exchange: form.exchange || undefined,
        industry: form.industry || undefined,
        holding: form.holding || undefined,
        keyword: form.keyword || undefined,
        lookback: Number(form.lookback),
        system_side: form.systemSide || undefined,
        price_rule: form.priceRule || undefined,
        volume_rule: form.volumeRule || undefined,
        ma_rule: form.maRule || undefined,
        macd_rule: form.macdRule || undefined,
        bb_rule: form.bbRule || undefined,
        rsi_rule: form.rsiRule || undefined,
        psar_rule: form.psarRule || undefined,
        ichimoku_rule: form.ichimokuRule || undefined,
        sort_by: form.sortBy || undefined,
      });

      if (!mountedRef.current) return;

      setData(result);
      setError(null);
    } catch (err) {
      if (!mountedRef.current) return;

      if (!silent) {
        setError(err instanceof Error ? err.message : "Không tải được dữ liệu screener.");
        setData(null);
      }
    } finally {
      requestInFlightRef.current = false;

      if (!mountedRef.current) return;

      if (!silent) {
        setLoading(false);
      }
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setHasSearched(true);
    await loadScreener();
  }

  function handleReset() {
    setForm(DEFAULT_FORM);
    setData(null);
    setError(null);
    setHasSearched(false);
    setLoading(false);
    setActiveTab("base");
  }

  useEffect(() => {
    if (!hasSearched) return;

    const intervalId = window.setInterval(() => {
      if (document.hidden) return;
      loadScreener({ silent: true });
    }, SCREENER_REFRESH_MS);

    return () => {
      window.clearInterval(intervalId);
    };
  }, [hasSearched, form]);

  return (
    <div className="space-y-4">
      <form onSubmit={handleSubmit} className="liquid-glass rounded-[24px] p-4 md:p-5">
        <div className="flex flex-wrap gap-2">
          <TabButton
            label="Bộ lọc nền"
            active={activeTab === "base"}
            onClick={() => setActiveTab("base")}
          />
          <TabButton
            label="Tín hiệu hệ thống"
            active={activeTab === "system"}
            onClick={() => setActiveTab("system")}
          />
          <TabButton
            label="Lọc kỹ thuật"
            active={activeTab === "technical"}
            onClick={() => setActiveTab("technical")}
          />
        </div>

        <div className="mt-4">
          {activeTab === "base" ? (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3 xl:grid-cols-6">
              <FilterSelect
                label="Mode"
                value={form.mode}
                onChange={(v) => updateField("mode", v)}
                options={availableModes.map((x) => ({
                  value: x,
                  label: x === "mid" ? "Trung hạn" : x === "short" ? "Ngắn hạn" : x,
                }))}
              />

              <FilterSelect
                label="Timeframe"
                value={form.timeframe}
                onChange={(v) => updateField("timeframe", v)}
                options={availableTimeframes.map((x) => ({
                  value: x,
                  label: x === "D" ? "Ngày" : x === "W" ? "Tuần" : x === "M" ? "Tháng" : x,
                }))}
              />

              <FilterSelect
                label="Sàn"
                value={form.exchange}
                onChange={(v) => updateField("exchange", v)}
                options={[
                  { value: "", label: "Tất cả" },
                  ...exchanges.map((x) => ({
                    value: x,
                    label: x === "HSX" ? "HOSE" : x,
                  })),
                ]}
              />

              <FilterSelect
                label="Ngành"
                value={form.industry}
                onChange={(v) => updateField("industry", v)}
                options={[
                  { value: "", label: "Tất cả" },
                  ...industries.map((x) => ({ value: x, label: x })),
                ]}
              />

              <FilterInput
                label="Từ khóa"
                value={form.keyword}
                onChange={(v) => updateField("keyword", v)}
                placeholder="HPG, FPT..."
              />

              <FilterSelect
                label="Sắp xếp"
                value={form.sortBy}
                onChange={(v) => updateField("sortBy", v)}
                options={[
                  { value: "recent_signal", label: "Tín hiệu gần nhất · KLGD giảm dần" },
                  { value: "change_pct_desc", label: "% thay đổi giảm dần" },
                  { value: "price_desc", label: "Giá giảm dần" },
                  { value: "volume_desc", label: "KLGD giảm dần" },
                  { value: "symbol_asc", label: "Mã A-Z" },
                ]}
              />
            </div>
          ) : null}

          {activeTab === "system" ? (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3 xl:grid-cols-6">
              <FilterSelect
                label="Thời gian"
                value={form.lookback}
                onChange={(v) => updateField("lookback", v)}
                options={[
                  { value: "1", label: "Hôm nay" },
                  { value: "5", label: "5 phiên" },
                  { value: "10", label: "10 phiên" },
                  { value: "20", label: "20 phiên" },
                  { value: "60", label: "60 phiên" },
                ]}
              />

              <FilterSelect
                label="Báo mua/bán"
                value={form.systemSide}
                onChange={(v) => updateField("systemSide", v)}
                options={[
                  { value: "", label: "Tất cả" },
                  { value: "BUY", label: "Có BUY" },
                  { value: "SELL", label: "Có SELL" },
                ]}
              />

              <FilterSelect
                label="Signal"
                value={form.signal}
                onChange={(v) => updateField("signal", v)}
                options={[
                  { value: "", label: "Tất cả" },
                  { value: "BUY", label: "BUY" },
                  { value: "HOLD", label: "HOLD" },
                  { value: "SELL", label: "SELL" },
                ]}
              />

              <FilterSelect
                label="Signal code"
                value={form.signalCode}
                onChange={(v) => updateField("signalCode", v)}
                options={[
                  { value: "", label: "Tất cả" },
                  { value: "BUY1", label: "BUY1" },
                  { value: "BUY2", label: "BUY2" },
                  { value: "BUY3", label: "BUY3" },
                  { value: "SELL1", label: "SELL1" },
                  { value: "SELL2", label: "SELL2" },
                ]}
              />

              <FilterSelect
                label="Vị thế"
                value={form.holding}
                onChange={(v) => updateField("holding", v)}
                options={[
                  { value: "", label: "Tất cả" },
                  { value: "true", label: "Đang giữ" },
                  { value: "false", label: "Chưa giữ" },
                ]}
              />
            </div>
          ) : null}

          {activeTab === "technical" ? (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3 xl:grid-cols-6">
              <FilterSelect
                label="Giá"
                value={form.priceRule}
                onChange={(v) => updateField("priceRule", v)}
                options={[
                  { value: "", label: "Tất cả" },
                  { value: "week_high", label: "Vượt đỉnh tuần" },
                  { value: "week_low", label: "Thủng đáy tuần" },
                  { value: "month_high", label: "Vượt đỉnh tháng" },
                  { value: "month_low", label: "Thủng đáy tháng" },
                  { value: "quarter_high", label: "Vượt đỉnh quý" },
                  { value: "quarter_low", label: "Thủng đáy quý" },
                  { value: "six_month_high", label: "Vượt đỉnh 6 tháng" },
                  { value: "six_month_low", label: "Thủng đáy 6 tháng" },
                  { value: "year_high", label: "Vượt đỉnh năm" },
                  { value: "year_low", label: "Thủng đáy năm" },
                  { value: "all_time_high", label: "Vượt đỉnh mọi thời đại" },
                  { value: "all_time_low", label: "Thủng đáy mọi thời đại" },
                ]}
              />

              <FilterSelect
                label="Khối lượng"
                value={form.volumeRule}
                onChange={(v) => updateField("volumeRule", v)}
                options={[
                  { value: "", label: "Tất cả" },
                  { value: "lt_100k", label: "Avg vol < 100k" },
                  { value: "100k_500k", label: "100k đến < 500k" },
                  { value: "gte_500k", label: "Avg vol >= 500k" },
                  { value: "spike", label: "Volume spike" },
                ]}
              />

              <FilterSelect
                label="MA"
                value={form.maRule}
                onChange={(v) => updateField("maRule", v)}
                options={[
                  { value: "", label: "Tất cả" },
                  { value: "ma50_cross_up_ma200", label: "MA50 cắt lên MA200" },
                  { value: "ma50_above_ma200", label: "MA50 trên MA200" },
                  { value: "price_cross_up_ma20", label: "Giá cắt lên MA20" },
                  { value: "price_above_ma20", label: "Giá trên MA20" },
                  { value: "price_cross_up_ma50", label: "Giá cắt lên MA50" },
                  { value: "price_above_ma50", label: "Giá trên MA50" },
                  { value: "price_cross_up_ma100", label: "Giá cắt lên MA100" },
                  { value: "price_above_ma100", label: "Giá trên MA100" },
                  { value: "price_cross_up_ma200", label: "Giá cắt lên MA200" },
                  { value: "price_above_ma200", label: "Giá trên MA200" },
                ]}
              />

              <FilterSelect
                label="MACD"
                value={form.macdRule}
                onChange={(v) => updateField("macdRule", v)}
                options={[
                  { value: "", label: "Tất cả" },
                  { value: "macd_cross_up_signal", label: "MACD cắt lên Signal" },
                  { value: "macd_above_signal", label: "MACD trên Signal" },
                ]}
              />

              <FilterSelect
                label="Bollinger"
                value={form.bbRule}
                onChange={(v) => updateField("bbRule", v)}
                options={[
                  { value: "", label: "Tất cả" },
                  { value: "bb_break_upper", label: "Vượt biên trên" },
                  { value: "bb_break_lower", label: "Vượt biên dưới" },
                  { value: "bb_touch_upper", label: "Chạm biên trên" },
                  { value: "bb_touch_lower", label: "Chạm biên dưới" },
                ]}
              />

              <FilterSelect
                label="RSI"
                value={form.rsiRule}
                onChange={(v) => updateField("rsiRule", v)}
                options={[
                  { value: "", label: "Tất cả" },
                  { value: "rsi_ge_70", label: "RSI >= 70" },
                  { value: "rsi_le_30", label: "RSI <= 30" },
                ]}
              />

              <FilterSelect
                label="Parabolic SAR"
                value={form.psarRule}
                onChange={(v) => updateField("psarRule", v)}
                options={[
                  { value: "", label: "Tất cả" },
                  { value: "psar_cross_up", label: "Giá cắt lên PSAR" },
                  { value: "price_above_psar", label: "Giá trên PSAR" },
                ]}
              />

              <FilterSelect
                label="Ichimoku"
                value={form.ichimokuRule}
                onChange={(v) => updateField("ichimokuRule", v)}
                options={[
                  { value: "", label: "Tất cả" },
                  { value: "price_above_ichimoku_cloud", label: "Giá trên mây Ichimoku" },
                ]}
              />
            </div>
          ) : null}
        </div>

        <div className="mt-4 flex flex-col gap-3 sm:flex-row">
          <button
            type="submit"
            disabled={loading || metaLoading}
            className="inline-flex h-11 items-center justify-center gap-2 rounded-full bg-emerald-400 px-5 text-sm font-semibold text-slate-950 transition hover:bg-emerald-300 disabled:cursor-not-allowed disabled:opacity-70"
          >
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            Lọc kết quả
          </button>

          <button
            type="button"
            onClick={handleReset}
            className="inline-flex h-11 items-center justify-center rounded-full bg-white/[0.06] px-5 text-sm font-medium text-slate-200 transition hover:bg-white/[0.08]"
          >
            Xóa bộ lọc
          </button>
        </div>
      </form>

      {hasSearched ? (
        <>
          <div className="grid grid-cols-4 gap-2 md:gap-3">
            <SummaryCard label="Tổng" value={String(data?.summary.total ?? 0)} tone="text-white" />
            <SummaryCard label="BUY" value={String(data?.summary.buy ?? 0)} tone="text-emerald-400" />
            <SummaryCard label="HOLD" value={String(data?.summary.hold ?? 0)} tone="text-cyan-300" />
            <SummaryCard label="SELL" value={String(data?.summary.sell ?? 0)} tone="text-rose-400" />
          </div>

          <div className="rounded-full bg-white/[0.06] px-4 py-2 text-sm text-slate-300">
            Tổng số mã phù hợp: {data?.summary.total ?? 0}
          </div>

          {activeChips.length ? (
            <div className="flex flex-wrap gap-2">
              {activeChips.map((chip) => (
                <span
                  key={chip}
                  className="rounded-full bg-white/[0.06] px-3 py-1 text-xs text-slate-300"
                >
                  {chip}
                </span>
              ))}
            </div>
          ) : null}
        </>
      ) : null}

      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} />
      ) : hasSearched && data ? (
        <ResultsTable data={data} />
      ) : (
        <IdleState />
      )}
    </div>
  );
}

function LoadingState() {
  return (
    <section className="liquid-glass rounded-[24px] p-4 md:p-5">
      <div className="flex items-center gap-3 text-white">
        <Loader2 className="h-5 w-5 animate-spin text-emerald-300" />
        <div>
          <div className="font-medium">Đang tải dữ liệu screener...</div>
          <div className="mt-1 text-sm text-slate-400">
            Hệ thống đang lọc dữ liệu theo điều kiện bạn chọn.
          </div>
        </div>
      </div>

      <div className="mt-5 space-y-3">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="h-14 animate-pulse rounded-[16px] bg-white/[0.05]" />
        ))}
      </div>
    </section>
  );
}

function IdleState() {
  return (
    <section className="liquid-glass rounded-[24px] p-4 md:p-5">
      <div className="text-base font-semibold text-white">
        Chưa có kết quả sàng lọc
      </div>
      <div className="mt-2 text-sm leading-6 text-slate-400">
        Chọn các điều kiện lọc ở 3 nhóm phía trên, sau đó bấm{" "}
        <span className="text-slate-200">Lọc kết quả</span>.
      </div>
    </section>
  );
}

function ErrorState({ message }: { message: string }) {
  return (
    <section className="liquid-glass rounded-[24px] p-4 md:p-5">
      <div className="text-base font-semibold text-rose-300">
        Không tải được dữ liệu
      </div>
      <div className="mt-2 text-sm leading-6 text-slate-400">{message}</div>
    </section>
  );
}

function ResultsTable({ data }: { data: ScreenerResponse }) {
  return (
    <section className="liquid-glass rounded-[24px] p-4 md:p-5">
      <div className="flex flex-col gap-2 md:flex-row md:items-end md:justify-between">
        <div>
          <h2 className="text-xl font-semibold text-white">
            Kết quả sàng lọc
          </h2>
          <p className="mt-1 text-sm soft-text">
            Mặc định sắp xếp theo tín hiệu gần nhất, rồi khối lượng giao dịch
            giảm dần.
          </p>
        </div>

        <div className="rounded-full bg-white/[0.06] px-4 py-2 text-sm text-slate-300">
          Mode: {String(data.filters.mode).toUpperCase()} · Timeframe: {data.filters.timeframe}
        </div>
      </div>

      <div className="mt-5 overflow-hidden rounded-[24px] bg-white/[0.04]">
        <div className="hidden grid-cols-[0.7fr_1.2fr_0.7fr_0.8fr_1fr_1fr_0.8fr_0.9fr_0.9fr_0.9fr_0.9fr_1fr_0.9fr] gap-4 border-b border-white/8 px-5 py-4 text-[11px] font-medium uppercase tracking-[0.18em] text-slate-400 xl:grid">
          <div>Mã</div>
          <div>Doanh nghiệp</div>
          <div>Giá</div>
          <div>% đổi</div>
          <div>Tín hiệu</div>
          <div>Khuyến nghị</div>
          <div>Entry</div>
          <div>Target 1</div>
          <div>Target 2</div>
          <div>Target 3</div>
          <div>Stoploss</div>
          <div>Tín hiệu gần nhất</div>
          <div>Watchlist</div>
        </div>

        <div className="divide-y divide-white/6">
          {data.items.map((row, index) => (
            <div key={`${row.symbol ?? "unknown"}-${index}`}>
              <div className="hidden grid-cols-[0.7fr_1.2fr_0.7fr_0.8fr_1fr_1fr_0.8fr_0.9fr_0.9fr_0.9fr_0.9fr_1fr_0.9fr] gap-4 px-5 py-4 xl:grid">
                <div className="flex items-center">
                  <Link
                    href={`/stock/${row.symbol}`}
                    onClick={() => {
                      if (row.symbol) setStockLoadingSymbol(row.symbol);
                    }}
                    className="font-semibold text-white hover:text-emerald-300"
                  >
                    {row.symbol}
                  </Link>
                </div>

                <div className="min-w-0">
                  <div className="truncate text-sm text-slate-200">
                    {row.company_name ?? row.industry ?? "--"}
                  </div>
                  <div className="mt-1 text-xs text-slate-500">
                    {row.industry ?? row.exchange ?? "--"}
                  </div>
                </div>

                <div className="text-sm font-medium text-slate-100">
                  {formatIndex(row.price)}
                </div>

                <div
                  className={`text-sm font-medium ${
                    (row.change_pct ?? 0) > 0
                      ? "text-emerald-400"
                      : (row.change_pct ?? 0) < 0
                        ? "text-rose-400"
                        : "text-slate-100"
                  }`}
                >
                  {formatPercent(row.change_pct)}
                </div>

                <div className="flex items-center gap-2">
                  <SignalBadge signal={row.signal} />
                  {row.signal_code ? <SignalCodeBadge code={row.signal_code} /> : null}
                </div>

                <div className="text-sm text-slate-200">{row.action ?? "--"}</div>
                <div className="text-sm text-slate-200">{formatIndex(row.entry_price)}</div>
                <div className="text-sm text-slate-200">{formatIndex(row.target1)}</div>
                <div className="text-sm text-slate-200">{formatIndex(row.target2)}</div>
                <div className="text-sm text-slate-200">{formatIndex(row.target3)}</div>
                <div className="text-sm text-slate-200">{formatIndex(row.stop_loss)}</div>
                <div className="text-sm text-slate-200">
                  <div>{row.last_signal_label ?? "--"}</div>
                  <div className="mt-1 text-xs text-slate-500">
                    {formatDateTime(row.last_signal_time ?? row.snapshot_time)}
                  </div>
                  <div className="mt-1 text-xs text-slate-500">
                    KLGD: {formatIndex(row.last_volume)}
                  </div>
                </div>
                <div>
                  {row.symbol ? <WatchlistToggleButton symbol={row.symbol} compact /> : null}
                </div>
              </div>

              <div className="space-y-3 px-4 py-4 xl:hidden">
                <div className="flex items-start justify-between gap-4">
                  <div className="min-w-0">
                    <Link
                      href={`/stock/${row.symbol}`}
                      onClick={() => {
                        if (row.symbol) setStockLoadingSymbol(row.symbol);
                      }}
                      className="font-semibold text-white hover:text-emerald-300"
                    >
                      {row.symbol}
                    </Link>
                    <div className="mt-1 text-sm text-slate-400">
                      {row.company_name ?? row.industry ?? "--"}
                    </div>
                    <div className="mt-1 text-xs text-slate-500">
                      {row.industry ?? row.exchange ?? "--"}
                    </div>
                  </div>

                  <div className="flex flex-col items-end gap-2">
                    <SignalBadge signal={row.signal} />
                    {row.signal_code ? <SignalCodeBadge code={row.signal_code} /> : null}
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <MobileMetric label="Giá" value={formatIndex(row.price)} />
                  <MobileMetric label="% thay đổi" value={formatPercent(row.change_pct)} colored />
                  <MobileMetric label="Entry" value={formatIndex(row.entry_price)} />
                  <MobileMetric label="Target 1" value={formatIndex(row.target1)} />
                  <MobileMetric label="Target 2" value={formatIndex(row.target2)} />
                  <MobileMetric label="Target 3" value={formatIndex(row.target3)} />
                  <MobileMetric label="Stoploss" value={formatIndex(row.stop_loss)} />
                  <MobileMetric
                    label="Trạng thái"
                    value={row.holding ? "Đang nắm giữ" : "Theo dõi"}
                  />
                </div>

                <div className="rounded-[16px] bg-white/[0.05] px-3 py-2.5">
                  <div className="text-[11px] muted-text">Khuyến nghị</div>
                  <div className="mt-1 text-sm font-medium text-slate-100">
                    {row.action ?? "--"}
                  </div>
                </div>

                <div className="rounded-[16px] bg-white/[0.05] px-3 py-2.5">
                  <div className="text-[11px] muted-text">Tín hiệu gần nhất</div>
                  <div className="mt-1 text-sm font-medium text-slate-100">
                    {row.last_signal_label ?? "--"}
                  </div>
                  <div className="mt-1 text-xs text-slate-500">
                    {formatDateTime(row.last_signal_time ?? row.snapshot_time)}
                  </div>
                  <div className="mt-1 text-xs text-slate-500">
                    KLGD: {formatIndex(row.last_volume)}
                  </div>
                </div>

                <div className="flex justify-end">
                  {row.symbol ? <WatchlistToggleButton symbol={row.symbol} compact /> : null}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function TabButton({
  label,
  active,
  onClick,
}: {
  label: string;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`rounded-full px-4 py-2 text-sm font-medium transition ${
        active
          ? "bg-white/[0.12] text-white"
          : "bg-white/[0.05] text-slate-300 hover:bg-white/[0.08] hover:text-white"
      }`}
    >
      {label}
    </button>
  );
}

function FilterSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Array<{ value: string; label: string }>;
}) {
  return (
    <GlassSelect
      label={label}
      value={value}
      onChange={onChange}
      options={options}
    />
  );
}

function FilterInput({
  label,
  value,
  onChange,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
}) {
  return (
    <label className="block">
      <div className="mb-2 text-[11px] font-medium uppercase tracking-[0.18em] text-slate-400">
        {label}
      </div>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="input-glass h-11 w-full rounded-[16px] px-4 text-sm text-slate-100 outline-none placeholder:text-slate-500"
      />
    </label>
  );
}

function SummaryCard({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: string;
}) {
  return (
    <div className="liquid-card rounded-[16px] px-2 py-2.5 text-center md:rounded-[20px] md:px-4 md:py-3">
      <div className="text-[9px] font-medium uppercase tracking-[0.08em] muted-text md:text-[11px] md:tracking-[0.18em]">
        {label}
      </div>
      <div className={`mt-1 text-base font-semibold md:mt-1.5 md:text-xl ${tone}`}>
        {value}
      </div>
    </div>
  );
}

function SignalBadge({ signal }: { signal: "BUY" | "HOLD" | "SELL" }) {
  const cls =
    signal === "BUY"
      ? "bg-emerald-400/12 text-emerald-300"
      : signal === "HOLD"
        ? "bg-cyan-400/12 text-cyan-300"
        : "bg-rose-400/12 text-rose-300";

  return (
    <span className={`inline-flex rounded-full px-3 py-1 text-xs font-semibold ${cls}`}>
      {signal}
    </span>
  );
}

function SignalCodeBadge({ code }: { code: string }) {
  const upper = code.toUpperCase();

  const cls = upper.startsWith("BUY")
    ? "border border-emerald-400/20 bg-emerald-500/10 text-emerald-200"
    : upper.startsWith("SELL")
      ? "border border-rose-400/20 bg-rose-500/10 text-rose-200"
      : "border border-white/10 bg-white/[0.08] text-slate-300";

  return (
    <span className={`inline-flex rounded-full px-2.5 py-1 text-[11px] font-semibold ${cls}`}>
      {code}
    </span>
  );
}

function MobileMetric({
  label,
  value,
  colored,
}: {
  label: string;
  value: string;
  colored?: boolean;
}) {
  const valueClass = colored
    ? value.startsWith("+")
      ? "text-emerald-400"
      : value.startsWith("-")
        ? "text-rose-400"
        : "text-slate-100"
    : "text-slate-100";

  return (
    <div className="rounded-[16px] bg-white/[0.05] px-3 py-2.5">
      <div className="text-[11px] muted-text">{label}</div>
      <div className={`mt-1 text-sm font-medium ${valueClass}`}>{value}</div>
    </div>
  );
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "--";

  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;

  return new Intl.DateTimeFormat("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(parsed);
}

function labelOf(value: string) {
  const map: Record<string, string> = {
    BUY: "Có BUY",
    SELL: "Có SELL",
    week_high: "Vượt đỉnh tuần",
    week_low: "Thủng đáy tuần",
    month_high: "Vượt đỉnh tháng",
    month_low: "Thủng đáy tháng",
    quarter_high: "Vượt đỉnh quý",
    quarter_low: "Thủng đáy quý",
    six_month_high: "Vượt đỉnh 6 tháng",
    six_month_low: "Thủng đáy 6 tháng",
    year_high: "Vượt đỉnh năm",
    year_low: "Thủng đáy năm",
    all_time_high: "Vượt đỉnh mọi thời đại",
    all_time_low: "Thủng đáy mọi thời đại",
    lt_100k: "Avg vol < 100k",
    "100k_500k": "100k đến < 500k",
    gte_500k: "Avg vol >= 500k",
    spike: "Volume spike",
    ma50_cross_up_ma200: "MA50 cắt lên MA200",
    ma50_above_ma200: "MA50 trên MA200",
    price_cross_up_ma20: "Giá cắt lên MA20",
    price_above_ma20: "Giá trên MA20",
    price_cross_up_ma50: "Giá cắt lên MA50",
    price_above_ma50: "Giá trên MA50",
    price_cross_up_ma100: "Giá cắt lên MA100",
    price_above_ma100: "Giá trên MA100",
    price_cross_up_ma200: "Giá cắt lên MA200",
    price_above_ma200: "Giá trên MA200",
    macd_cross_up_signal: "MACD cắt lên Signal",
    macd_above_signal: "MACD trên Signal",
    bb_break_upper: "Vượt biên trên",
    bb_break_lower: "Vượt biên dưới",
    bb_touch_upper: "Chạm biên trên",
    bb_touch_lower: "Chạm biên dưới",
    rsi_ge_70: "RSI >= 70",
    rsi_le_30: "RSI <= 30",
    psar_cross_up: "Giá cắt lên PSAR",
    price_above_psar: "Giá trên PSAR",
    price_above_ichimoku_cloud: "Giá trên mây Ichimoku",
    recent_signal: "Tín hiệu gần nhất · KLGD giảm dần",
    change_pct_desc: "% thay đổi giảm dần",
    price_desc: "Giá giảm dần",
    volume_desc: "KLGD giảm dần",
    symbol_asc: "Mã A-Z",
  };

  return map[value] ?? value;
}