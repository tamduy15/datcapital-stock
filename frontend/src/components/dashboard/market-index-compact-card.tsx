import { formatIndex, formatPercent, formatSignedNumber } from "@/lib/format/number";
import type { MarketIndex } from "@/types/dashboard";

export function MarketIndexCompactCard({ item }: { item: MarketIndex }) {
  const isUp = (item.change ?? 0) > 0;
  const isDown = (item.change ?? 0) < 0;

  const toneClass = isUp
    ? "text-emerald-400"
    : isDown
      ? "text-rose-400"
      : "text-slate-100";

  return (
    <div className="liquid-card rounded-[18px] px-2 py-3 text-center md:rounded-[24px] md:px-4 md:py-4">
      <div className="text-[9px] font-medium uppercase tracking-[0.08em] muted-text md:text-[11px] md:tracking-[0.2em]">
        {item.symbol}
      </div>

      <div className="mt-1 text-base font-semibold tracking-[-0.03em] text-white md:mt-2 md:text-[1.8rem] md:tracking-[-0.04em]">
        {formatIndex(item.last_price)}
      </div>

      <div className={`mt-1 text-[10px] font-medium ${toneClass} md:mt-2 md:text-sm`}>
        <span className="hidden md:inline">
          {formatSignedNumber(item.change)} · {formatPercent(item.change_pct)}
        </span>
        <span className="md:hidden">{formatPercent(item.change_pct)}</span>
      </div>
    </div>
  );
}