import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { formatIndex, formatPercent, formatSignedNumber } from "@/lib/format/number";
import type { MarketInsightResponse } from "@/types/dashboard";

export function MarketInsightPanel({
  insight,
}: {
  insight: MarketInsightResponse;
}) {
  const toneClass =
    insight.market_view.label === "Tích cực"
      ? "text-emerald-300"
      : insight.market_view.label === "Thận trọng"
        ? "text-rose-300"
        : "text-cyan-300";

  return (
    <section className="liquid-glass rounded-[24px] p-5 md:p-6">
      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-3 xl:flex-row xl:items-start xl:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-3">
              <h2 className="text-xl font-semibold text-white">Nhận định thị trường</h2>
              <span className={`rounded-full bg-white/[0.06] px-3 py-1 text-sm font-medium ${toneClass}`}>
                {insight.market_view.label}
              </span>
            </div>

            <p className="mt-2 max-w-3xl text-base leading-7 text-slate-300">
              {insight.market_view.summary}
            </p>
          </div>

          <div className="grid grid-cols-3 gap-3 xl:min-w-[300px]">
            <MiniMetric label="Mã tăng" value={String(insight.breadth.advancers)} tone="text-emerald-400" />
            <MiniMetric label="Mã giảm" value={String(insight.breadth.decliners)} tone="text-rose-400" />
            <MiniMetric label="Đứng giá" value={String(insight.breadth.unchanged)} tone="text-slate-200" />
          </div>
        </div>

        {insight.indices.length ? (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
            {insight.indices.map((item) => (
              <IndexInsightCard key={item.symbol} item={item} />
            ))}
          </div>
        ) : null}

        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <IndustryCompact title="Ngành nổi bật" items={insight.top_industries} positive />
          <IndustryCompact title="Ngành yếu" items={insight.weak_industries} />
        </div>
      </div>
    </section>
  );
}

function IndexInsightCard({
  item,
}: {
  item: MarketInsightResponse["indices"][number];
}) {
  const isUp = (item.change ?? 0) > 0;
  const isDown = (item.change ?? 0) < 0;

  const toneClass = isUp
    ? "text-emerald-400"
    : isDown
      ? "text-rose-400"
      : "text-slate-100";

  const labelClass =
    item.label === "Tích cực"
      ? "text-emerald-300"
      : item.label === "Thận trọng"
        ? "text-rose-300"
        : "text-cyan-300";

  return (
    <div className="rounded-[18px] bg-white/[0.05] px-4 py-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="text-sm font-semibold text-white">{item.symbol}</div>
          <div className={`mt-1 text-xs font-medium ${labelClass}`}>{item.label}</div>
        </div>

        <div
          className={`flex h-8 w-8 items-center justify-center rounded-full ${
            isUp
              ? "bg-emerald-400/12 text-emerald-300"
              : isDown
                ? "bg-rose-400/12 text-rose-300"
                : "bg-white/[0.08] text-slate-300"
          }`}
        >
          {isUp ? (
            <ArrowUpRight className="h-4 w-4" />
          ) : isDown ? (
            <ArrowDownRight className="h-4 w-4" />
          ) : (
            <Minus className="h-4 w-4" />
          )}
        </div>
      </div>

      <div className="mt-3 text-2xl font-semibold tracking-[-0.03em] text-white">
        {formatIndex(item.last_price)}
      </div>

      <div className={`mt-2 text-sm font-semibold ${toneClass}`}>
        {formatSignedNumber(item.change)} · {formatPercent(item.change_pct)}
      </div>

      <div className="mt-3 text-sm leading-6 text-slate-400">
        {item.summary}
      </div>
    </div>
  );
}

function MiniMetric({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: string;
}) {
  return (
    <div className="rounded-[16px] bg-white/[0.05] px-4 py-3 text-center">
      <div className="text-[11px] uppercase tracking-[0.14em] muted-text">{label}</div>
      <div className={`mt-1 text-lg font-semibold ${tone}`}>{value}</div>
    </div>
  );
}

function IndustryCompact({
  title,
  items,
  positive,
}: {
  title: string;
  items: Array<{
    industry: string | null;
    count: number;
    avg_change_pct: number | null;
    symbols: Array<{
      symbol: string | null;
      change_pct: number | null;
    }>;
  }>;
  positive?: boolean;
}) {
  return (
    <div className="rounded-[20px] bg-white/[0.05] p-4">
      <div className="text-sm font-semibold text-white">{title}</div>

      <div className="mt-3 space-y-3">
        {items.length ? (
          items.slice(0, 3).map((item, index) => (
            <div
              key={`${item.industry ?? "industry"}-${index}`}
              className="rounded-[16px] bg-white/[0.04] px-4 py-3"
            >
              <div className="flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="truncate text-sm font-medium text-slate-100">
                    {item.industry ?? "Chưa rõ ngành"}
                  </div>
                  <div className="mt-1 text-xs text-slate-500">{item.count} mã</div>
                </div>

                <div className={`text-sm font-semibold ${positive ? "text-emerald-400" : "text-rose-400"}`}>
                  {formatPercent(item.avg_change_pct)}
                </div>
              </div>

              {item.symbols.length ? (
                <div className="mt-3 flex flex-wrap gap-2">
                  {item.symbols.map((s, idx) => {
                    const sUp = (s.change_pct ?? 0) > 0;
                    const sDown = (s.change_pct ?? 0) < 0;

                    return (
                      <span
                        key={`${s.symbol ?? "sym"}-${idx}`}
                        className={`rounded-full px-2.5 py-1 text-xs ${
                          sUp
                            ? "bg-emerald-400/12 text-emerald-300"
                            : sDown
                              ? "bg-rose-400/12 text-rose-300"
                              : "bg-white/[0.06] text-slate-300"
                        }`}
                      >
                        {s.symbol}
                        {s.change_pct != null ? ` ${formatPercent(s.change_pct)}` : ""}
                      </span>
                    );
                  })}
                </div>
              ) : null}
            </div>
          ))
        ) : (
          <div className="rounded-[16px] bg-white/[0.04] px-4 py-4 text-sm text-slate-400">
            Chưa có đủ dữ liệu.
          </div>
        )}
      </div>
    </div>
  );
}