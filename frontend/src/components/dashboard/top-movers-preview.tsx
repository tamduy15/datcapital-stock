import { formatPercent, formatPrice } from "@/lib/format/number";
import type { TopMoverItem } from "@/types/dashboard";

export function TopMoversPreview({
  gainers,
  losers,
}: {
  gainers: TopMoverItem[];
  losers: TopMoverItem[];
}) {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <MoverList title="Top tăng giá" items={gainers} positive />
      <MoverList title="Top giảm giá" items={losers} />
    </div>
  );
}

function MoverList({
  title,
  items,
  positive = false,
}: {
  title: string;
  items: TopMoverItem[];
  positive?: boolean;
}) {
  return (
    <div className="rounded-[24px] bg-white/[0.05] p-4">
      <div className="text-sm font-semibold text-white">{title}</div>

      <div className="mt-4 space-y-3">
        {items.map((item, index) => (
          <div
            key={`${item.symbol ?? "unknown"}-${index}`}
            className="flex items-center justify-between rounded-[18px] bg-white/[0.045] px-4 py-3"
          >
            <div>
              <div className="text-sm font-semibold text-white">{item.symbol ?? "--"}</div>
              <div className="mt-1 text-xs text-slate-400">
                Giá {formatPrice(item.price)}
              </div>
            </div>

            <div className="text-right">
              <div
                className={`text-sm font-semibold ${
                  positive ? "text-emerald-400" : "text-rose-400"
                }`}
              >
                {formatPercent(item.change_pct)}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                {formatPrice(item.change)}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}