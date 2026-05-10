import type { StockChartResponse } from "@/types/stock-chart";
import { StockChartCanvas } from "@/components/stock/stock-chart-canvas";

export function StockChartPanel({
  chartData,
  selectedMode,
  selectedTimeframe,
  onChangeMode,
  onChangeTimeframe,
  isLoading = false,
}: {
  chartData: StockChartResponse;
  selectedMode: "short" | "mid";
  selectedTimeframe: "D" | "W" | "M";
  onChangeMode: (mode: "short" | "mid") => void;
  onChangeTimeframe: (timeframe: "D" | "W" | "M") => void;
  isLoading?: boolean;
}) {
  const lastClose = chartData.bars.length
    ? chartData.bars[chartData.bars.length - 1].close
    : null;

  const entryPrice = chartData.current_position.entry_price;
  const performancePct =
    entryPrice != null && lastClose != null
      ? ((lastClose - entryPrice) / entryPrice) * 100
      : null;

  return (
    <section className="liquid-glass flex h-full min-h-[760px] flex-col rounded-[32px] p-5 md:min-h-[820px] md:p-6 xl:min-h-0">
      <div className="rounded-[22px] bg-white/[0.05] px-4 py-3">
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1fr_auto_1fr] xl:items-center">
          <div className="flex flex-col gap-2 xl:items-start">
            <div className="text-[10px] font-medium uppercase tracking-[0.16em] muted-text">
              Mode
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                onClick={() => onChangeMode("mid")}
                className={`rounded-full px-4 py-2 text-sm font-medium transition ${
                  selectedMode === "mid"
                    ? "bg-white/[0.10] text-white"
                    : "bg-white/[0.05] text-slate-300 hover:bg-white/[0.08]"
                }`}
              >
                Trung hạn
              </button>
              <button
                onClick={() => onChangeMode("short")}
                className={`rounded-full px-4 py-2 text-sm font-medium transition ${
                  selectedMode === "short"
                    ? "bg-white/[0.10] text-white"
                    : "bg-white/[0.05] text-slate-300 hover:bg-white/[0.08]"
                }`}
              >
                Ngắn hạn
              </button>
            </div>
          </div>

          <div className="flex flex-col gap-2 xl:items-center">
            <div className="text-[10px] font-medium uppercase tracking-[0.16em] muted-text">
              Timeframe
            </div>

            <div className="flex flex-wrap gap-2">
              {(["D", "W", "M"] as const).map((tf) => (
                <button
                  key={tf}
                  onClick={() => onChangeTimeframe(tf)}
                  className={`rounded-full px-4 py-2 text-sm font-medium transition ${
                    selectedTimeframe === tf
                      ? "bg-white/[0.10] text-white"
                      : "bg-white/[0.05] text-slate-300 hover:bg-white/[0.08]"
                  }`}
                >
                  {tf}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-col gap-2 xl:items-end">
            <div className="flex flex-nowrap gap-2 overflow-x-auto pb-1 xl:overflow-visible">
              <MiniStatBadge
                label="Hiệu suất"
                value={
                  performancePct != null
                    ? `${performancePct > 0 ? "+" : ""}${performancePct.toFixed(2)}%`
                    : "Chưa có"
                }
                positive={performancePct != null && performancePct >= 0}
                negative={performancePct != null && performancePct < 0}
              />
              <MiniStatBadge
                label="Entry"
                value={entryPrice != null ? entryPrice.toFixed(2) : "Chưa có"}
              />
              <MiniStatBadge
                label="Trạng thái"
                value={chartData.current_position.holding ? "Có vị thế" : "Đứng ngoài"}
              />
            </div>
          </div>
        </div>
      </div>

      <div className="relative mt-5 flex-1 overflow-hidden rounded-[28px] bg-[linear-gradient(180deg,rgba(255,255,255,0.03)_0%,rgba(255,255,255,0.015)_100%)]">
        {isLoading ? (
          <div className="absolute inset-0 z-10 flex items-center justify-center bg-slate-950/20 backdrop-blur-[1px]">
            <div className="rounded-full bg-white/[0.08] px-4 py-2 text-sm text-slate-200">
              Đang tải chart...
            </div>
          </div>
        ) : null}

        <StockChartCanvas data={chartData} />
      </div>
    </section>
  );
}

function MiniStatBadge({
  label,
  value,
  positive,
  negative,
}: {
  label: string;
  value: string;
  positive?: boolean;
  negative?: boolean;
}) {
  return (
    <div className="shrink-0 rounded-full bg-white/[0.06] px-3 py-2 xl:min-w-[108px]">
      <div className="text-[9px] font-medium uppercase tracking-[0.14em] muted-text whitespace-nowrap">
        {label}
      </div>
      <div
        className={`mt-0.5 text-sm font-semibold whitespace-nowrap ${
          positive ? "text-emerald-400" : negative ? "text-rose-400" : "text-white"
        }`}
      >
        {value}
      </div>
    </div>
  );
}