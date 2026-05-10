"use client";

import { Star, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  addWatchlist,
  getWatchlistStatus,
  removeWatchlist,
} from "@/lib/api/watchlist-api";
import { emitWatchlistChanged } from "@/lib/watchlist-events";
import { showAppToast } from "@/lib/app-toast";
import { handleExpiredSession, isAuthExpiredMessage } from "@/lib/auth-session";


type WatchlistToggleButtonProps = {
  symbol: string;
  compact?: boolean;
  onChanged?: (inWatchlist: boolean) => void;
};

export function WatchlistToggleButton({
  symbol,
  compact = false,
  onChanged,
}: WatchlistToggleButtonProps) {
  const router = useRouter();
  const cleanSymbol = String(symbol || "").trim().toUpperCase();

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [inWatchlist, setInWatchlist] = useState(false);

  useEffect(() => {
    let mounted = true;

    async function loadStatus() {
      try {
        setLoading(true);
        const result = await getWatchlistStatus(cleanSymbol);
        if (!mounted) return;
        setInWatchlist(Boolean(result.in_watchlist));
      } catch {
        if (!mounted) return;
        setInWatchlist(false);
      } finally {
        if (mounted) setLoading(false);
      }
    }

    if (cleanSymbol) {
      loadStatus();
    } else {
      setLoading(false);
      setInWatchlist(false);
    }

    return () => {
      mounted = false;
    };
  }, [cleanSymbol]);

  async function handleToggle(e: React.MouseEvent<HTMLButtonElement>) {
    e.preventDefault();
    e.stopPropagation();

    if (!cleanSymbol || saving) return;

    try {
      setSaving(true);

      if (inWatchlist) {
        setInWatchlist(false);
        onChanged?.(false);

        await removeWatchlist(cleanSymbol);
        emitWatchlistChanged();
        showAppToast(`Đã xóa ${cleanSymbol} khỏi watchlist`, "success");
      } else {
        setInWatchlist(true);
        onChanged?.(true);

        await addWatchlist(cleanSymbol);
        emitWatchlistChanged();
        showAppToast(`Đã thêm ${cleanSymbol} vào watchlist`, "success");
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : "Có lỗi xảy ra";

      if (message === "AUTH_REQUIRED" || isAuthExpiredMessage(message)) {
        handleExpiredSession(`/stock/${cleanSymbol}`, message);
        return;
      }

      setInWatchlist((prev) => !prev);
      onChanged?.(!inWatchlist);
      showAppToast(message, "error");
    } finally {
      setSaving(false);
    }
  }

  if (compact) {
    return (
      <button
        type="button"
        onClick={handleToggle}
        disabled={loading || saving}
        className={`inline-flex h-8 items-center justify-center gap-1 rounded-full px-2.5 text-[10px] font-medium transition ${
          inWatchlist
            ? "bg-amber-400/15 text-amber-300 hover:bg-amber-400/20"
            : "bg-white/[0.06] text-slate-200 hover:bg-white/[0.08]"
        } disabled:cursor-not-allowed disabled:opacity-70`}
      >
        {loading || saving ? (
          <Loader2 className="h-3 w-3 animate-spin" />
        ) : (
          <Star className={`h-3 w-3 ${inWatchlist ? "fill-current" : ""}`} />
        )}
        {inWatchlist ? "Đã thêm" : "+ Watchlist"}
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={handleToggle}
      disabled={loading || saving}
      className={`inline-flex h-10 items-center justify-center gap-1.5 rounded-full px-3.5 text-[11px] font-medium transition ${
        inWatchlist
          ? "bg-amber-400/15 text-amber-300 hover:bg-amber-400/20"
          : "bg-white/[0.06] text-slate-200 hover:bg-white/[0.08]"
      } disabled:cursor-not-allowed disabled:opacity-70`}
    >
      {loading || saving ? (
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
      ) : (
        <Star className={`h-3.5 w-3.5 ${inWatchlist ? "fill-current" : ""}`} />
      )}
      {inWatchlist ? "Đã thêm Watchlist" : "+ Watchlist"}
    </button>
  );
}