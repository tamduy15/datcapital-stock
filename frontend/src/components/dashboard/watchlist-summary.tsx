export function WatchlistSummary({
  total,
  buy,
  hold,
  sell,
  failed = 0,
}: {
  total: number;
  buy: number;
  hold: number;
  sell: number;
  failed?: number;
}) {
  const summaryItems = [
    { label: "Tổng số mã", value: String(total), tone: "text-white" },
    { label: "BUY", value: String(buy), tone: "text-emerald-400" },
    { label: "HOLD", value: String(hold), tone: "text-cyan-300" },
    { label: "SELL", value: String(sell), tone: "text-rose-400" },
    { label: "Lỗi", value: String(failed), tone: "text-amber-300" },
  ];

  return (
    <div className="grid grid-cols-5 gap-2 md:gap-4">
      {summaryItems.map((item) => (
        <div
          key={item.label}
          className="liquid-card rounded-[18px] px-2 py-3 text-center md:rounded-[24px] md:px-5 md:py-4"
        >
          <div className="text-[9px] font-medium uppercase tracking-[0.08em] muted-text md:text-[11px] md:tracking-[0.2em]">
            {item.label}
          </div>
          <div className={`mt-1 text-lg font-semibold md:mt-2 md:text-2xl ${item.tone}`}>
            {item.value}
          </div>
        </div>
      ))}
    </div>
  );
}