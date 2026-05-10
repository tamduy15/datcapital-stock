"use client";

import Link from "next/link";
import { Lock, ArrowRight } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { getAccessToken } from "@/lib/auth-storage";
import { LoginModal } from "@/components/auth/login-modal";

const gatedItems = [
  {
    title: "Vào Dashboard",
    desc: "Theo dõi watchlist, tín hiệu và nhận định thị trường",
    href: "/dashboard",
    primary: true,
  },
  {
    title: "Xem Screener",
    desc: "Lọc tín hiệu và điều kiện kỹ thuật toàn thị trường",
    href: "/screener",
  },
  {
    title: "Chi tiết cổ phiếu",
    desc: "Chart, tín hiệu, target, stoploss",
    href: "/stock/HPG",
  },
  {
    title: "Tin tức",
    desc: "Tin tài chính, doanh nghiệp và thị trường",
    href: "/news",
  },
];

export function HomeGatedActions() {
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const [loginOpen, setLoginOpen] = useState(false);
  const [nextHref, setNextHref] = useState("/dashboard");

  useEffect(() => {
    setIsLoggedIn(Boolean(getAccessToken()));
  }, []);

  function handleLockedClick(href: string) {
    setNextHref(href);
    setLoginOpen(true);
  }

  return (
    <>
      <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2">
        {gatedItems.map((item) =>
          isLoggedIn ? (
            <Link
              key={item.href}
              href={item.href}
              className={
                item.primary
                  ? "flex h-14 items-center justify-center gap-2 rounded-full bg-emerald-400 px-6 text-sm font-semibold text-slate-950 transition hover:bg-emerald-300"
                  : "input-glass flex h-14 items-center justify-center gap-2 rounded-full px-6 text-sm font-semibold text-white"
              }
            >
              {item.title}
              <ArrowRight className="h-4 w-4" />
            </Link>
          ) : (
            <button
              key={item.href}
              type="button"
              onClick={() => handleLockedClick(item.href)}
              className="group flex h-14 items-center justify-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-6 text-sm font-semibold text-slate-300 opacity-75 transition hover:opacity-100"
              title="Đăng nhập để mở khóa"
            >
              <Lock className="h-4 w-4 text-amber-300" />
              {item.title}
            </button>
          )
        )}
      </div>

      <LoginModal
        open={loginOpen}
        onClose={() => setLoginOpen(false)}
        nextHref={nextHref}
      />
    </>
  );
}