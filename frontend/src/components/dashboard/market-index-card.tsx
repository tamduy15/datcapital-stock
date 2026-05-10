import {
  formatIndex,
  formatPercent,
  formatSignedNumber,
  formatVolume,
} from "@/lib/format/number";
import type { MarketIndex } from "@/types/dashboard";

type Props = {
  item: MarketIndex;
};

export function MarketIndexCard({ item }: Props) {
  const isUp = (item.change ?? 0) > 0;
  const isDown = (item.change ?? 0) < 0;

  const numberClass = isUp
    ? "metric-up"
    : isDown
      ? "metric-down"
      : "metric-flat";

  const changePillClass = isUp
    ? "bg-emerald-400/12 text-emerald-300"
    : isDown
      ? "bg-rose-400/12 text-rose-300"
      : "bg-white/[0.08] text-slate-300";

  return (
    <div className="liquid-card rounded-[28px] p-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="text-[11px] font-medium uppercase tracking-[0.22em] muted-text">
            {item.symbol}
          </div>
          <h3 className="mt-2 text-[1.35rem] font-semibold text-white">
            {item.name}
          </h3>
        </div>

        <div className="rounded-full border border-white/10 bg-white/[0.05] px-3 py-1 text-[11px] font-semibold text-slate-200">
          LIVE
        </div>
      </div>

      <div className="mt-6 flex items-end justify-between gap-4">
        <div>
          <div className={`text-[2.5rem] font-semibold leading-none tracking-[-0.04em] ${numberClass}`}>
            {formatIndex(item.last_price)}
          </div>
          <div className="mt-2 text-sm text-slate-400">
            Khối lượng:{" "}
            <span className="font-medium text-slate-200">{formatVolume(item.volume)}</span>
          </div>
        </div>

        <div className={`rounded-full px-3 py-2 text-sm font-semibold ${changePillClass}`}>
          {formatSignedNumber(item.change)} · {formatPercent(item.change_pct)}
        </div>
      </div>

      <div className="mt-6 grid grid-cols-2 gap-3">
        <MetricItem label="Mở cửa" value={formatIndex(item.open)} />
        <MetricItem label="Tham chiếu" value={formatIndex(item.reference_price)} />
        <MetricItem label="Cao nhất" value={formatIndex(item.high)} />
        <MetricItem label="Thấp nhất" value={formatIndex(item.low)} />
      </div>
    </div>
  );
}

function MetricItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[20px] bg-white/[0.05] px-4 py-3">
      <div className="text-[12px] muted-text">{label}</div>
      <div className="mt-1 text-[15px] font-semibold text-slate-100">{value}</div>
    </div>
  );
}