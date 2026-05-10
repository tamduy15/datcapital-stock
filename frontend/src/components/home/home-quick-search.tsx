"use client";

import { Loader2 } from "lucide-react";
import { useState,useEffect } from "react";
import { StockSearchBox } from "@/components/stock/stock-search-box";
import { usePathname } from "next/navigation";

export function HomeQuickSearch() {
  const [searchLoadingSymbol, setSearchLoadingSymbol] = useState<string | null>(null);
  const pathname = usePathname();

    useEffect(() => {
    setSearchLoadingSymbol(null);
    }, [pathname]);

  return (
    <>
      <div className="mt-6">
        <StockSearchBox
          placeholder="Nhập mã như HPG, FPT, VCI, CTG..."
          onNavigateStart={(symbol) => setSearchLoadingSymbol(symbol)}
          inputClassName="input-glass flex h-14 items-center gap-3 rounded-[22px] px-4"
          dropdownClassName="top-[calc(100%+12px)]"
        />
      </div>

      {searchLoadingSymbol ? (
        <div className="fixed inset-0 z-[95] flex items-center justify-center bg-black/45 backdrop-blur-sm">
          <div className="w-[min(92vw,420px)] rounded-[28px] border border-white/10 bg-[linear-gradient(180deg,rgba(20,34,54,0.94)_0%,rgba(11,21,34,0.92)_100%)] p-6 text-center shadow-[0_24px_60px_rgba(0,0,0,0.35)]">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-emerald-400/12">
              <Loader2 className="h-6 w-6 animate-spin text-emerald-300" />
            </div>
            <div className="mt-4 text-lg font-semibold text-white">
              Đang phân tích mã {searchLoadingSymbol}...
            </div>
            <div className="mt-2 text-sm leading-6 text-slate-400">
              Hệ thống đang tải dữ liệu chi tiết, biểu đồ và tín hiệu.
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}