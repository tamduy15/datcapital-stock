import Link from "next/link";

type WatchlistItem = {
  symbol: string;
  companyName: string;
  lastPrice: string;
  changePct: string;
  latestSignal: string;
  action: string;
  target: string;
  stoploss: string;
  holding: boolean;
};

const watchlistItems: WatchlistItem[] = [
  {
    symbol: "HPG",
    companyName: "Tập đoàn Hòa Phát",
    lastPrice: "28.45",
    changePct: "+3.62%",
    latestSignal: "BUY #1",
    action: "Có thể mua",
    target: "31.30",
    stoploss: "26.46",
    holding: true,
  },
  {
    symbol: "FPT",
    companyName: "CTCP FPT",
    lastPrice: "121.20",
    changePct: "+2.15%",
    latestSignal: "HOLD",
    action: "Tiếp tục nắm giữ",
    target: "133.32",
    stoploss: "112.72",
    holding: true,
  },
  {
    symbol: "VCI",
    companyName: "Chứng khoán Vietcap",
    lastPrice: "36.80",
    changePct: "+1.92%",
    latestSignal: "BUY #2",
    action: "Gia tăng tỷ trọng",
    target: "40.48",
    stoploss: "34.22",
    holding: false,
  },
  {
    symbol: "SSI",
    companyName: "Chứng khoán SSI",
    lastPrice: "33.25",
    changePct: "-1.25%",
    latestSignal: "SELL #1",
    action: "Giảm tỷ trọng",
    target: "—",
    stoploss: "31.92",
    holding: false,
  },
];

export function WatchlistPreview() {
  return (
    <div className="space-y-4">
      {watchlistItems.map((item) => (
        <div
          key={item.symbol}
          className="rounded-[24px] bg-white/[0.05] p-4 md:p-5"
        >
          <div className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-3">
                <div className="text-lg font-semibold text-white">{item.symbol}</div>

                <span
                  className={`rounded-full px-3 py-1 text-xs font-semibold ${
                    item.holding
                      ? "bg-emerald-400/12 text-emerald-300"
                      : "bg-white/[0.08] text-slate-300"
                  }`}
                >
                  {item.holding ? "Đang nắm giữ" : "Theo dõi"}
                </span>

                <span className="rounded-full bg-white/[0.08] px-3 py-1 text-xs font-medium text-slate-300">
                  {item.latestSignal}
                </span>
              </div>

              <div className="mt-2 text-sm text-slate-400">{item.companyName}</div>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:min-w-[680px]">
              <Metric label="Giá" value={item.lastPrice} highlight />
              <Metric label="% thay đổi" value={item.changePct} positive={item.changePct.startsWith("+")} negative={item.changePct.startsWith("-")} />
              <Metric label="Target" value={item.target} />
              <Metric label="Stoploss" value={item.stoploss} />
            </div>
          </div>

          <div className="mt-4 flex flex-col gap-3 rounded-[20px] bg-white/[0.04] px-4 py-4 md:flex-row md:items-center md:justify-between">
            <div>
              <div className="text-xs uppercase tracking-[0.18em] text-slate-500">
                Hệ thống khuyến nghị
              </div>
              <div className="mt-1 text-sm font-medium text-slate-100">{item.action}</div>
            </div>

            <Link
              href={`/stock/${item.symbol}`}
              className="inline-flex h-11 items-center justify-center rounded-full bg-white/[0.08] px-5 text-sm font-medium text-slate-100 transition hover:bg-white/[0.12]"
            >
              Xem chi tiết
            </Link>
          </div>
        </div>
      ))}
    </div>
  );
}

function Metric({
  label,
  value,
  highlight,
  positive,
  negative,
}: {
  label: string;
  value: string;
  highlight?: boolean;
  positive?: boolean;
  negative?: boolean;
}) {
  const valueClass = highlight
    ? "text-white"
    : positive
      ? "text-emerald-400"
      : negative
        ? "text-rose-400"
        : "text-slate-100";

  return (
    <div className="rounded-[18px] bg-white/[0.05] px-4 py-3">
      <div className="text-[12px] muted-text">{label}</div>
      <div className={`mt-1 text-[15px] font-semibold ${valueClass}`}>{value}</div>
    </div>
  );
}