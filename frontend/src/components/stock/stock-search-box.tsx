"use client";

import { Loader2, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { searchStocks, type StockSearchItem } from "@/lib/api/stock-search-api";
import { WatchlistToggleButton } from "@/components/watchlist/watchlist-toggle-button";

type StockSearchBoxProps = {
  placeholder?: string;
  className?: string;
  inputClassName?: string;
  dropdownClassName?: string;
  compact?: boolean;
  onNavigateStart?: (symbol: string) => void;
};

export function StockSearchBox({
  placeholder = "Nhập mã như HPG, FPT, VCI...",
  className = "",
  inputClassName = "",
  dropdownClassName = "",
  compact = false,
  onNavigateStart,
}: StockSearchBoxProps) {
  const router = useRouter();
  const rootRef = useRef<HTMLDivElement | null>(null);

  const [query, setQuery] = useState("");
  const [items, setItems] = useState<StockSearchItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [navigating, setNavigating] = useState(false);

  const trimmed = query.trim();

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (!rootRef.current) return;
      if (!rootRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  useEffect(() => {
    if (!trimmed) {
      setItems([]);
      setLoading(false);
      return;
    }

    let cancelled = false;
    const t = setTimeout(async () => {
      try {
        setLoading(true);
        const result = await searchStocks(trimmed, 8);
        if (cancelled) return;
        setItems(result.items ?? []);
        setOpen(true);
      } catch {
        if (cancelled) return;
        setItems([]);
        setOpen(true);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 250);

    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [trimmed]);

  const exactSymbol = useMemo(() => {
    const upper = trimmed.toUpperCase();
    return items.find((x) => (x.symbol ?? "").toUpperCase() === upper);
  }, [items, trimmed]);

  function goToSymbol(symbol: string) {
    setNavigating(true);
    setOpen(false);
    onNavigateStart?.(symbol);
    router.push(`/stock/${symbol}`);
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!trimmed) return;

    const target = exactSymbol?.symbol ?? trimmed.toUpperCase();
    goToSymbol(target);
  }

  return (
    <div ref={rootRef} className={`relative ${className}`}>
      <form onSubmit={handleSubmit} className={inputClassName}>
        <Search className={compact ? "h-4 w-4 text-slate-400" : "h-5 w-5 text-slate-400"} />
        <input
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
          }}
          onFocus={() => {
            if (trimmed || items.length) setOpen(true);
          }}
          placeholder={placeholder}
          className="w-full bg-transparent text-sm text-slate-100 outline-none placeholder:text-slate-400"
        />
        {loading || navigating ? <Loader2 className="h-4 w-4 animate-spin text-emerald-300" /> : null}
      </form>

      {open && (trimmed || loading) ? (
        <div
          className={`absolute left-0 right-0 top-[calc(100%+10px)] z-[80] rounded-[22px] border border-white/10 bg-[linear-gradient(180deg,rgba(20,34,54,0.92)_0%,rgba(11,21,34,0.90)_100%)] p-2 shadow-[0_24px_60px_rgba(0,0,0,0.35)] backdrop-blur-[24px] ${dropdownClassName}`}
        >
          {loading ? (
            <div className="flex items-center gap-3 rounded-[16px] px-4 py-4 text-sm text-slate-300">
              <Loader2 className="h-4 w-4 animate-spin text-emerald-300" />
              Đang tìm mã cổ phiếu...
            </div>
          ) : items.length ? (
            <div className="space-y-1">
              {items.map((item, index) => {
                const symbol = item.symbol ?? "--";
                return (
                  <div
                    key={`${symbol}-${index}`}
                    className="flex items-start justify-between gap-3 rounded-[16px] px-4 py-3 transition hover:bg-white/[0.06]"
                  >
                    <button
                      type="button"
                      onClick={() => item.symbol && goToSymbol(item.symbol)}
                      className="min-w-0 flex-1 text-left"
                    >
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-white">{symbol}</span>
                        {item.exchange ? (
                          <span className="rounded-full bg-white/[0.08] px-2 py-0.5 text-[10px] text-slate-300">
                            {item.exchange === "HSX" ? "HOSE" : item.exchange}
                          </span>
                        ) : null}
                      </div>

                      <div className="mt-1 truncate text-sm text-slate-300">
                        {item.company_name ?? "Đang cập nhật tên doanh nghiệp"}
                      </div>

                      {item.industry ? (
                        <div className="mt-1 text-xs text-slate-500">{item.industry}</div>
                      ) : null}
                    </button>

                    <div className="shrink-0">
                      {item.symbol ? <WatchlistToggleButton symbol={item.symbol} compact /> : null}
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="rounded-[16px] px-4 py-4 text-sm text-slate-400">
              Không tìm thấy mã phù hợp.
            </div>
          )}

          {trimmed && !loading ? (
            <div className="mt-2 border-t border-white/8 px-3 pt-2 text-xs text-slate-500">
              Enter để mở mã <span className="text-slate-300">{(exactSymbol?.symbol ?? trimmed).toUpperCase()}</span>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}