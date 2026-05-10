import { WatchlistToggleButton } from "@/components/watchlist/watchlist-toggle-button";

type StockHeaderProps = {
  symbol: string;
  companyName: string;
  industry: string;
  exchange: string;
  price: string;
  changeValue: string;
  changePct: string;
  signal: "BUY" | "HOLD" | "SELL";
  action: string;
  target: string;
  targetLabel?: string;
  stoploss: string;
};

export function StockHeader({
  symbol,
  companyName,
  industry,
  exchange,
  price,
  changeValue,
  changePct,
  signal,
  action,
  target,
  targetLabel,
  stoploss,
}: StockHeaderProps) {
  const signalClass =
    signal === "BUY"
      ? "bg-emerald-400/12 text-emerald-300"
      : signal === "HOLD"
        ? "bg-cyan-400/12 text-cyan-300"
        : "bg-rose-400/12 text-rose-300";

  const changeClass = changePct.startsWith("+")
    ? "text-emerald-400"
    : changePct.startsWith("-")
      ? "text-rose-400"
      : "text-slate-100";

  return (
    <section className="liquid-glass rounded-[22px] px-3.5 py-3.5 md:px-4 md:py-4">
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1.15fr_0.8fr_1.05fr] xl:items-center">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <div className="text-xl font-semibold tracking-[-0.05em] text-white md:text-2xl">
              {symbol}
            </div>

            <Tag>{industry}</Tag>
            <Tag>{exchange}</Tag>

            <span className={`rounded-full px-3 py-1 text-xs font-semibold ${signalClass}`}>
              {signal}
            </span>
          </div>

          <div className="mt-2 flex flex-wrap items-center gap-2">
            <div className="min-w-0 truncate text-sm text-slate-400">{companyName}</div>
            <WatchlistToggleButton symbol={symbol} />
          </div>
        </div>

        <div>
          <div className="flex flex-wrap items-end gap-3">
            <div className="text-[1.6rem] font-semibold leading-none tracking-[-0.05em] text-white md:text-[2rem]">
              {price}
            </div>

            <div className={`pb-1 text-sm font-medium ${changeClass}`}>
              {changeValue} · {changePct}
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
          <InfoCard label="Khuyến nghị" value={action} />
          <InfoCard label={targetLabel ?? "Target gần"} value={target} />
          <InfoCard label="Stoploss" value={stoploss} />
        </div>
      </div>
    </section>
  );
}

function Tag({ children }: { children: React.ReactNode }) {
  return (
    <span className="rounded-full bg-white/[0.06] px-3 py-1 text-xs font-medium text-slate-300">
      {children}
    </span>
  );
}

function InfoCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[16px] bg-white/[0.05] px-3 py-2.5">
      <div className="text-[10px] font-medium uppercase tracking-[0.16em] muted-text">
        {label}
      </div>
      <div className="mt-1 text-[13px] font-semibold text-white md:text-sm">
        {value}
      </div>
    </div>
  );
}