"use client";

import Link from "next/link";
import { Trash2 } from "lucide-react";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { formatIndex, formatPercent } from "@/lib/format/number";
import { removeWatchlist } from "@/lib/api/watchlist-api";
import type { DashboardWatchlistItem } from "@/types/dashboard";
import { handleExpiredSession, isAuthExpiredMessage } from "@/lib/auth-session";
import { setStockLoadingSymbol } from "@/lib/stock-route-loading";

export function WatchlistTable({
  rows,
  onRemoved,
}: {
  rows: DashboardWatchlistItem[];
  onRemoved?: () => Promise<void> | void;
}) {
  const pathname = usePathname();
  const [removingSymbol, setRemovingSymbol] = useState<string | null>(null);

  async function handleRemove(symbol: string) {
    const ok = window.confirm(`Xóa ${symbol} khỏi watchlist?`);
    if (!ok) return;

    try {
      setRemovingSymbol(symbol);
      await removeWatchlist(symbol);
      await onRemoved?.();
    } catch (err) {
      const message = err instanceof Error ? err.message : "Xóa watchlist thất bại";

      if (message === "AUTH_REQUIRED" || isAuthExpiredMessage(message)) {
        handleExpiredSession(pathname || "/dashboard", message);
        return;
      }

      alert(message);
    } finally {
      setRemovingSymbol(null);
    }
  }

  return (
    <div className="overflow-hidden rounded-[24px] bg-white/[0.04]">
      <div className="hidden grid-cols-[0.7fr_1.2fr_0.7fr_0.8fr_1fr_1.1fr_0.8fr_0.8fr_0.8fr_0.55fr] gap-4 border-b border-white/8 px-5 py-4 text-[11px] font-medium uppercase tracking-[0.18em] text-slate-400 xl:grid">
        <div>Mã</div>
        <div>Doanh nghiệp</div>
        <div>Giá</div>
        <div>% thay đổi</div>
        <div>Tín hiệu</div>
        <div>Khuyến nghị</div>
        <div>Entry</div>
        <div>Target</div>
        <div>Stoploss</div>
        <div></div>
      </div>

      <div className="divide-y divide-white/6">
        {rows.map((row, index) => {
          const isRemoving = removingSymbol === row.symbol;

          return (
            <div key={`${row.symbol ?? "unknown"}-${index}`}>
              <div className="hidden grid-cols-[0.7fr_1.2fr_0.7fr_0.8fr_1fr_1.1fr_0.8fr_0.8fr_0.8fr_0.55fr] gap-4 px-5 py-4 xl:grid">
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
                <div className="text-sm text-slate-200">{formatIndex(row.target)}</div>
                <div className="text-sm text-slate-200">{formatIndex(row.stoploss)}</div>

                <div className="flex items-center justify-end">
                  {row.symbol ? (
                    <button
                      type="button"
                      onClick={() => handleRemove(row.symbol!)}
                      disabled={isRemoving}
                      className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-rose-400/10 text-rose-300 transition hover:bg-rose-400/18 disabled:cursor-not-allowed disabled:opacity-50"
                      title="Xóa khỏi watchlist"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  ) : null}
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
                  <MobileMetric
                    label="% thay đổi"
                    value={formatPercent(row.change_pct)}
                    colored
                  />
                  <MobileMetric label="Entry" value={formatIndex(row.entry_price)} />
                  <MobileMetric label="Target" value={formatIndex(row.target)} />
                  <MobileMetric label="Stoploss" value={formatIndex(row.stoploss)} />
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

                {row.symbol ? (
                  <div className="flex justify-end">
                    <button
                      type="button"
                      onClick={() => handleRemove(row.symbol!)}
                      disabled={isRemoving}
                      className="inline-flex items-center gap-2 rounded-full bg-rose-400/10 px-4 py-2 text-sm font-medium text-rose-300 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <Trash2 className="h-4 w-4" />
                      {isRemoving ? "Đang xóa..." : "Xóa khỏi watchlist"}
                    </button>
                  </div>
                ) : null}
              </div>
            </div>
          );
        })}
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
    ? "bg-emerald-500/10 text-emerald-200 border border-emerald-400/20"
    : upper.startsWith("SELL")
      ? "bg-rose-500/10 text-rose-200 border border-rose-400/20"
      : "bg-white/[0.08] text-slate-300 border border-white/10";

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