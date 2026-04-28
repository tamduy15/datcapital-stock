import Link from "next/link";
import { cookies } from "next/headers";
import { ArrowRight, Lock, Search, Sparkles, TrendingUp } from "lucide-react";
import { TopNav } from "@/components/layout/top-nav";
import { HomeQuickSearch } from "@/components/home/home-quick-search";
import { HomeMarketOverviewSection } from "@/components/home/home-market-overview-section";
import { HomeTopMoversSection } from "@/components/home/home-top-movers-section";
import { HomeRecentArticlesSection } from "@/components/home/home-recent-articles-section";

const LOGIN_COOKIE_KEY = "datcapital_access_token";

export default async function HomePage() {
  const cookieStore = await cookies();
  const isLoggedIn = Boolean(cookieStore.get(LOGIN_COOKIE_KEY)?.value);


  return (
    <main className="relative min-h-screen pb-10 pt-4">
      <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
        <div className="hero-orb left-[8%] top-[16%] h-56 w-56 bg-cyan-400/18" />
        <div className="hero-orb orb-delay-1 right-[12%] top-[8%] h-72 w-72 bg-violet-500/18" />
        <div className="hero-orb orb-delay-2 bottom-[10%] left-[40%] h-56 w-56 bg-emerald-400/10" />
      </div>

      <TopNav />

      <div className="app-shell space-y-8 pt-8">
        <section className="grid grid-cols-1 gap-6 xl:grid-cols-[1.2fr_0.8fr]">
          <div className="liquid-glass rounded-[34px] p-6 md:p-8">
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-400/15 bg-emerald-400/10 px-4 py-2 text-[11px] font-semibold uppercase tracking-[0.24em] text-emerald-300">
              <Sparkles className="h-3.5 w-3.5" />
              DatCapital Stock
            </div>

            <h1 className="mt-5 max-w-3xl text-4xl font-semibold leading-tight text-white md:text-6xl">
              Hệ thống Tín hiệu Giao dịch Thông minh
            </h1>

            <p className="mt-4 max-w-2xl text-base leading-7 soft-text">
              Nắm bắt chính xác nhịp đập thị trường.
              Mọi dữ liệu phân tích, tín hiệu đều được đồng bộ trên cùng một màn hình, giúp bạn không bỏ lỡ bất kỳ cơ hội nào.
            </p>

            <div className="mt-6 flex flex-col gap-3 sm:flex-row">
              <ProtectedHeroLink
                isLoggedIn={isLoggedIn}
                href="/dashboard"
                label="Vào Dashboard"
                primary
              />
              <ProtectedHeroLink
                isLoggedIn={isLoggedIn}
                href="/screener"
                label="Xem Screener"
              />
            </div>
          </div>

          <div className="liquid-glass rounded-[34px] p-6">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-[11px] uppercase tracking-[0.22em] muted-text">
                  Tìm kiếm nhanh
                </div>
                <h2 className="mt-2 text-2xl font-semibold text-white">
                  Xem Tín hiệu - Phân tích cổ phiếu ngay
                </h2>
              </div>

              <div className="rounded-full bg-emerald-400/12 p-3 text-emerald-300">
                <Search className="h-5 w-5" />
              </div>
            </div>

            {isLoggedIn ? <HomeQuickSearch /> : <LockedSearchCard />}

            <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <ProtectedQuickLink
                isLoggedIn={isLoggedIn}
                title="Phân tích Chuyên sâu"
                desc="Nắm bắt xu hướng giá, nhận tín hiệu kịp thời và quản trị rủi ro với các vùng mua bán chuẩn xác."
                href="/stock/HPG"
              />
              <ProtectedQuickLink
                isLoggedIn={isLoggedIn}
                title="Danh mục Theo dõi"
                desc="Cập nhật liên tục biến động giá và tín hiệu của các cổ phiếu tiềm năng."
                href="/dashboard"
              />
              <ProtectedQuickLink
                isLoggedIn={isLoggedIn}
                title="Bộ lọc Cổ phiếu"
                desc="Công cụ sàng lọc chuyên sâu. Kết hợp nhiều điều kiện kỹ thuật để không bỏ lỡ bất kỳ điểm vào lệnh tiềm năng nào."
                href="/screener"
              />
              <ProtectedQuickLink
                isLoggedIn={isLoggedIn}
                title="Nhịp đập Thị trường"
                desc="Theo dõi sát sao các thông tin doanh nghiệp và sự kiện nóng tác động trực tiếp đến biến động của thị trường."
                href="/news"
              />
            </div>
          </div>
        </section>

        <HomeMarketOverviewSection />

        <section className="grid grid-cols-1 gap-5 xl:grid-cols-[1.1fr_0.9fr]">
          <HomeTopMoversSection />
          <HomeRecentArticlesSection />
        </section>
      </div>
    </main>
  );
}

function ProtectedHeroLink({
  isLoggedIn,
  href,
  label,
  primary = false,
}: {
  isLoggedIn: boolean;
  href: string;
  label: string;
  primary?: boolean;
}) {
  const baseClass = primary
    ? "flex h-14 items-center justify-center gap-2 rounded-full bg-emerald-400 px-6 text-sm font-semibold text-slate-950 transition hover:bg-emerald-300"
    : "input-glass flex h-14 items-center justify-center gap-2 rounded-full px-6 text-sm font-semibold text-white";

  if (isLoggedIn) {
    return (
      <Link href={href} className={baseClass}>
        {label}
        <ArrowRight className="h-4 w-4" />
      </Link>
    );
  }

  return (
    <Link
      href="/?login=1&next=/dashboard"
      className={`group relative ${baseClass}`}
      title="Đăng nhập để mở khóa"
    >
      <span className="flex items-center gap-2 transition group-hover:opacity-40">
        {label}
        <ArrowRight className="h-4 w-4" />
      </span>

      <span className="pointer-events-none absolute inset-0 flex items-center justify-center opacity-0 transition group-hover:opacity-100">
        <span className="inline-flex items-center gap-2 rounded-full bg-slate-950/78 px-4 py-2 text-sm font-semibold text-white">
          <Lock className="h-4 w-4 text-amber-300" />
          Đăng nhập để mở khóa
        </span>
      </span>
    </Link>
  );
}

function ProtectedQuickLink({
  isLoggedIn,
  title,
  desc,
  href,
}: {
  isLoggedIn: boolean;
  title: string;
  desc: string;
  href: string;
}) {
  if (isLoggedIn) {
    return (
      <Link
        href={href}
        className="rounded-[22px] bg-white/[0.05] px-4 py-4 transition hover:bg-white/[0.08]"
      >
        <div className="text-sm font-semibold text-white">{title}</div>
        <div className="mt-1 text-sm leading-6 text-slate-400">{desc}</div>
      </Link>
    );
  }

  return (
    <Link
      href={`/?login=1&next=${encodeURIComponent(href)}`}
      className="group relative rounded-[22px] bg-white/[0.05] px-4 py-4 transition hover:bg-white/[0.08]"
      title="Đăng nhập để mở khóa"
    >
      <div className="transition group-hover:opacity-35">
        <div className="text-sm font-semibold text-white">{title}</div>
        <div className="mt-1 text-sm leading-6 text-slate-400">{desc}</div>
      </div>

      <div className="pointer-events-none absolute inset-0 flex items-center justify-center opacity-0 transition group-hover:opacity-100">
        <span className="inline-flex items-center gap-2 rounded-full bg-slate-950/78 px-4 py-2 text-sm font-semibold text-white">
          <Lock className="h-4 w-4 text-amber-300" />
          Mở khóa tính năng
        </span>
      </div>
    </Link>
  );
}

function LockedSearchCard() {
  return (
    <Link
      href="/?login=1&next=%2Fstock%2FHPG"
      className="group mt-6 block rounded-[26px] border border-white/10 bg-white/[0.04] p-5 transition hover:bg-white/[0.06]"
      title="Đăng nhập để tìm kiếm và mở mã cổ phiếu"
    >
      <div className="transition group-hover:opacity-35">
        <div className="input-glass flex h-12 items-center rounded-[20px] px-4 text-sm text-slate-500">
          Nhập mã cổ phiếu để xem chi tiết...
        </div>
      </div>

      <div className="pointer-events-none absolute opacity-0 transition group-hover:opacity-100" />

      <div className="mt-4 flex items-center justify-center opacity-0 transition group-hover:opacity-100">
        <span className="inline-flex items-center gap-2 rounded-full bg-slate-950/78 px-4 py-2 text-sm font-semibold text-white">
          <Lock className="h-4 w-4 text-amber-300" />
          Đăng nhập để tìm kiếm
        </span>
      </div>
    </Link>
  );
}