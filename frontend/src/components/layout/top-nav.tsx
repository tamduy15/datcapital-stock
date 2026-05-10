"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  BarChart3,
  Bell,
  BellRing,
  BriefcaseBusiness,
  ChevronDown,
  CircleAlert,
  Info,
  KeyRound,
  Loader2,
  Lock,
  LogIn,
  LogOut,
  Menu,
  Search,
  ShieldAlert,
  Sparkles,
  User2,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { ChangePasswordModal } from "@/components/auth/change-password-modal";
import { LoginModal } from "@/components/auth/login-modal";
import { StockSearchBox } from "@/components/stock/stock-search-box";
import { getMe, logout, type AuthUser } from "@/lib/api/auth-api";
import { clearAccessToken, getAccessToken } from "@/lib/auth-storage";
import {
  handleExpiredSession,
  isAuthExpiredMessage,
  resetReauthState,
} from "@/lib/auth-session";
import { showAppToast } from "@/lib/app-toast";
import {
  getNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  type NotificationItem,
} from "@/lib/api/notifications-api";

const tabs = [
  { label: "Trang chủ", href: "/" },
  { label: "Dashboard", href: "/dashboard" },
  { label: "Screener", href: "/screener" },
  { label: "Tin tức", href: "/news" },
  { label: "Hướng dẫn", href: "/guide" },
];

type NotificationFilterKey = "all" | "trade" | "market" | "account" | "admin";

const notificationTabs: { key: NotificationFilterKey; label: string }[] = [
  { key: "all", label: "Tất cả" },
  { key: "trade", label: "Giao dịch" },
  { key: "market", label: "Thị trường" },
  { key: "account", label: "Tài khoản" },
  { key: "admin", label: "Admin" },
];

function getRemainingDaysText(expiresAt?: string | null) {
  if (!expiresAt) return "Không giới hạn";

  const target = new Date(expiresAt);
  if (Number.isNaN(target.getTime())) return "Không xác định";

  const now = new Date();
  const diffMs = target.getTime() - now.getTime();
  const diffDays = Math.ceil(diffMs / (1000 * 60 * 60 * 24));

  if (diffDays < 0) return "Đã hết hạn";
  if (diffDays === 0) return "Hết hạn hôm nay";

  return `${diffDays} ngày`;
}

function formatNotificationTime(value?: string | null) {
  if (!value) return "--";

  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;

  return new Intl.DateTimeFormat("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(parsed);
}

function getNotificationGroup(type: string): NotificationFilterKey {
  if (type.startsWith("watchlist_")) return "trade";
  if (type.startsWith("market_")) return "market";
  if (
    type === "account_expiry" ||
    type === "account_extended" ||
    type === "account_status" ||
    type === "account_security" ||
    type === "session"
  ) {
    return "account";
  }
  if (type === "admin_message") return "admin";
  return "all";
}

function getNotificationGroupLabel(type: string) {
  const group = getNotificationGroup(type);
  if (group === "trade") return "Giao dịch";
  if (group === "market") return "Thị trường";
  if (group === "account") return "Tài khoản";
  if (group === "admin") return "Admin";
  return "Khác";
}

function getNotificationTone(level: string) {
  if (level === "success") {
    return {
      dot: "bg-emerald-400",
      iconWrap: "bg-emerald-400/12 text-emerald-300",
      unreadWrap: "bg-emerald-400/8 hover:bg-emerald-400/12",
    };
  }

  if (level === "warning") {
    return {
      dot: "bg-amber-400",
      iconWrap: "bg-amber-400/12 text-amber-300",
      unreadWrap: "bg-amber-400/8 hover:bg-amber-400/12",
    };
  }

  if (level === "danger") {
    return {
      dot: "bg-rose-400",
      iconWrap: "bg-rose-400/12 text-rose-300",
      unreadWrap: "bg-rose-400/8 hover:bg-rose-400/12",
    };
  }

  return {
    dot: "bg-cyan-400",
    iconWrap: "bg-cyan-400/12 text-cyan-300",
    unreadWrap: "bg-cyan-400/8 hover:bg-cyan-400/12",
  };
}

function getNotificationIcon(type: string, level: string) {
  const className = "h-4 w-4";

  if (type.startsWith("watchlist_")) {
    return <BriefcaseBusiness className={className} />;
  }

  if (type.startsWith("market_")) {
    return <BarChart3 className={className} />;
  }

  if (type === "admin_message") {
    return <BellRing className={className} />;
  }

  if (type === "account_status" || type === "account_security" || type === "session") {
    return <ShieldAlert className={className} />;
  }

  if (type === "account_expiry" || type === "account_extended") {
    return <Sparkles className={className} />;
  }

  return level === "danger" || level === "warning" ? (
    <CircleAlert className={className} />
  ) : (
    <Info className={className} />
  );
}

export function TopNav() {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();

  const [openAccountMenu, setOpenAccountMenu] = useState(false);
  const [openChangePassword, setOpenChangePassword] = useState(false);
  const [openMobileMenu, setOpenMobileMenu] = useState(false);
  const [openNotifications, setOpenNotifications] = useState(false);
  const [openLoginModal, setOpenLoginModal] = useState(false);

  const [user, setUser] = useState<AuthUser | null>(null);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [notificationsLoading, setNotificationsLoading] = useState(false);
  const [notificationFilter, setNotificationFilter] =
    useState<NotificationFilterKey>("all");
  const [searchLoadingSymbol, setSearchLoadingSymbol] = useState<string | null>(null);

  const accountRef = useRef<HTMLDivElement | null>(null);
  const notifyRef = useRef<HTMLDivElement | null>(null);
  const loginModalHandledRef = useRef<string | null>(null);

  const nextHref = searchParams.get("next") || pathname || "/";
  const isLoggedIn = Boolean(user);

  const displayName = user?.full_name || user?.username || "";
  const displayRole = user?.role || "";
  const remainingDaysText = getRemainingDaysText(user?.expires_at);

  const filteredNotifications = useMemo(() => {
    return notifications.filter((item) => {
      if (notificationFilter === "all") return true;
      return getNotificationGroup(item.type) === notificationFilter;
    });
  }, [notifications, notificationFilter]);

  const isActive = (href: string) =>
    href === "/"
      ? pathname === "/"
      : pathname === href || pathname.startsWith(`${href}/`);

  async function loadMe() {
    try {
      const token = getAccessToken();
      if (!token) {
        setUser(null);
        return;
      }

      const result = await getMe();
      setUser(result);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Không lấy được tài khoản";

      if (isAuthExpiredMessage(message)) {
        setUser(null);
        handleExpiredSession(pathname || "/", message);
        return;
      }

      setUser(null);
    }
  }

  async function loadNotifications() {
    if (!isLoggedIn) {
      setNotifications([]);
      setUnreadCount(0);
      return;
    }

    try {
      setNotificationsLoading(true);
      const result = await getNotifications(20);
      setNotifications(result.items ?? []);
      setUnreadCount(result.unread_count ?? 0);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Không tải được thông báo";

      if (isAuthExpiredMessage(message)) {
        setUser(null);
        handleExpiredSession(pathname || "/", message);
      }
    } finally {
      setNotificationsLoading(false);
    }
  }
  
  async function refreshNotificationsOnly() {
    if (!isLoggedIn) return;

    try {
      const result = await getNotifications(20);
      setNotifications(result.items ?? []);
      setUnreadCount(result.unread_count ?? 0);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Không tải được thông báo";

      if (isAuthExpiredMessage(message)) {
        setUser(null);
        handleExpiredSession(pathname || "/", message);
      }
    }
  }
  
  async function handleOpenNotifications() {
    setOpenAccountMenu(false);
    const nextOpen = !openNotifications;
    setOpenNotifications(nextOpen);

    if (nextOpen && isLoggedIn) {
      await loadNotifications();
    }
  }

  async function handleLogout() {
    try {
      await logout();
    } catch {
      // bỏ qua lỗi backend logout
    }

    clearAccessToken();
    setUser(null);
    setNotifications([]);
    setUnreadCount(0);
    setOpenAccountMenu(false);
    setOpenMobileMenu(false);
    setOpenNotifications(false);
    setOpenLoginModal(false);
    resetReauthState();

    showAppToast("Đã đăng xuất", "info");
    window.location.href = "/";
  }

  function handleOpenLogin() {
    setOpenAccountMenu(false);
    setOpenMobileMenu(false);
    setOpenNotifications(false);
    setOpenLoginModal(true);
  }

  function handleCloseLogin() {
    setOpenLoginModal(false);
    resetReauthState();

    const params = new URLSearchParams(searchParams.toString());
    params.delete("login");
    params.delete("next");
    params.delete("reason");

    const next = params.toString() ? `/?${params.toString()}` : "/";
    router.replace(next);
  }

  useEffect(() => {
    loadMe();
  }, [pathname]);

  useEffect(() => {
    if (isLoggedIn) {
      loadNotifications();
    } else {
      setNotifications([]);
      setUnreadCount(0);
      setOpenNotifications(false);
    }
  }, [isLoggedIn, pathname]);

    useEffect(() => {
      if (!isLoggedIn) return;

      let cancelled = false;

      const intervalId = window.setInterval(async () => {
        if (document.hidden || cancelled) return;
        await refreshNotificationsOnly();
      }, 45000);

      return () => {
        cancelled = true;
        window.clearInterval(intervalId);
      };
    }, [isLoggedIn, pathname]);

  useEffect(() => {
    const loginFlag = searchParams.get("login");
    const reason = searchParams.get("reason") || "";
    const next = searchParams.get("next") || "";
    const key = `${loginFlag}|${reason}|${next}`;

    if (loginFlag === "1" && !isLoggedIn && loginModalHandledRef.current !== key) {
      loginModalHandledRef.current = key;
      setOpenLoginModal(true);
    }
  }, [searchParams, isLoggedIn]);

  useEffect(() => {
    setOpenAccountMenu(false);
    setOpenMobileMenu(false);
    setOpenNotifications(false);
    setSearchLoadingSymbol(null);
  }, [pathname]);

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      const target = event.target as Node;

      if (accountRef.current && !accountRef.current.contains(target)) {
        setOpenAccountMenu(false);
      }

      if (notifyRef.current && !notifyRef.current.contains(target)) {
        setOpenNotifications(false);
      }
    }

    function handleEscape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpenAccountMenu(false);
        setOpenMobileMenu(false);
        setOpenNotifications(false);
        setOpenChangePassword(false);
        setOpenLoginModal(false);
      }
    }

    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleEscape);

    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleEscape);
    };
  }, []);

  return (
    <>
      <header className="sticky top-4 z-40">
        <div className="mx-auto max-w-[1520px] space-y-3">
          <div className="flex items-center justify-between gap-3 rounded-[30px] border border-white/12 bg-[linear-gradient(180deg,rgba(255,255,255,0.12)_0%,rgba(255,255,255,0.03)_100%),linear-gradient(180deg,rgba(16,28,46,0.52)_0%,rgba(10,19,31,0.42)_100%)] px-4 py-3 shadow-[0_22px_55px_rgba(0,0,0,0.30),inset_0_1px_0_rgba(255,255,255,0.16)] backdrop-blur-[3px] saturate-[180%] md:px-5">
            <div className="flex min-w-0 items-center gap-3">
              <Link
                href="/"
                className="shrink-0 rounded-full border border-white/12 bg-white/[0.08] px-4 py-2 text-[12px] font-semibold uppercase tracking-[0.22em] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.10)]"
              >
                DatCapital Stock
              </Link>

              <nav className="hidden items-center gap-2 xl:flex">
                {tabs.map((tab) => (
                  <Link
                    key={tab.href}
                    href={tab.href}
                    className={`rounded-full px-4 py-2 text-sm font-medium transition ${
                      isActive(tab.href)
                        ? "bg-white/[0.12] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.10)]"
                        : "text-slate-300 hover:bg-white/[0.07] hover:text-white"
                    }`}
                  >
                    {tab.label}
                  </Link>
                ))}
              </nav>
            </div>

            <div className="flex items-center gap-2">
              <div className="relative z-0 hidden w-[300px] lg:block">
                {isLoggedIn ? (
                  <StockSearchBox
                    compact
                    placeholder="Tìm mã cổ phiếu..."
                    onNavigateStart={(symbol) => setSearchLoadingSymbol(symbol)}
                    inputClassName="flex h-11 items-center gap-2 rounded-full border border-white/10 bg-white/[0.06] px-4 backdrop-blur-[22px]"
                  />
                ) : (
                  <button
                    type="button"
                    onClick={handleOpenLogin}
                    className="group flex h-11 w-full items-center gap-2 rounded-full border border-white/10 bg-white/[0.06] px-4 text-left backdrop-blur-[22px]"
                    title="Đăng nhập để mở khóa tìm kiếm"
                  >
                    <Search className="h-4 w-4 text-slate-400 transition group-hover:opacity-35" />
                    <span className="text-sm text-slate-400 transition group-hover:opacity-35">
                      Tìm mã cổ phiếu...
                    </span>
                    <span className="ml-auto inline-flex items-center gap-1 rounded-full bg-slate-950/65 px-2.5 py-1 text-[11px] font-medium text-white opacity-0 transition group-hover:opacity-100">
                      <Lock className="h-3.5 w-3.5 text-amber-300" />
                      Mở khóa
                    </span>
                  </button>
                )}
              </div>

              <div className="relative hidden sm:block" ref={notifyRef}>
                <button
                  type="button"
                  onClick={handleOpenNotifications}
                  className="relative flex h-11 w-11 items-center justify-center rounded-full border border-white/10 bg-white/[0.06] backdrop-blur-[22px]"
                >
                  <Bell className="h-4 w-4 text-slate-200" />
                  {isLoggedIn && unreadCount > 0 ? (
                    <span className="absolute -right-1 -top-1 inline-flex min-w-[20px] items-center justify-center rounded-full bg-rose-500 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                      {unreadCount > 99 ? "99+" : unreadCount}
                    </span>
                  ) : null}
                </button>

                {openNotifications ? (
                  <div className="absolute right-0 top-[calc(100%+12px)] z-[120] w-[380px] overflow-hidden rounded-[22px] border border-white/10 bg-[linear-gradient(180deg,rgba(20,34,54,0.96)_0%,rgba(11,21,34,0.94)_100%)] shadow-[0_20px_50px_rgba(0,0,0,0.35)] backdrop-blur-[28px]">
                    <div className="flex items-center justify-between border-b border-white/8 px-4 py-3">
                      <div>
                        <div className="text-sm font-semibold text-white">Thông báo</div>
                        <div className="mt-1 text-xs text-slate-400">
                          {unreadCount > 0
                            ? `${unreadCount} thông báo chưa đọc`
                            : "Bạn đã đọc hết thông báo"}
                        </div>
                      </div>

                      {isLoggedIn ? (
                        <button
                          type="button"
                          onClick={async () => {
                            try {
                              await markAllNotificationsRead();
                              setNotifications((prev) =>
                                prev.map((item) => ({ ...item, is_read: true }))
                              );
                              setUnreadCount(0);
                              showAppToast("Đã đánh dấu tất cả là đã đọc", "success");
                            } catch (err) {
                              const message =
                                err instanceof Error
                                  ? err.message
                                  : "Không thể cập nhật thông báo";
                              if (isAuthExpiredMessage(message)) {
                                handleExpiredSession(pathname || "/", message);
                                return;
                              }
                              showAppToast(message, "error");
                            }
                          }}
                          className="rounded-full bg-white/[0.06] px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-white/[0.10]"
                        >
                          Đọc tất cả
                        </button>
                      ) : null}
                    </div>

                    <div className="flex flex-wrap gap-2 border-b border-white/8 px-3 py-3">
                      {notificationTabs.map((tab) => (
                        <button
                          key={tab.key}
                          type="button"
                          onClick={() => setNotificationFilter(tab.key)}
                          className={`rounded-full px-3 py-1.5 text-xs font-medium transition ${
                            notificationFilter === tab.key
                              ? "bg-emerald-400/12 text-emerald-300"
                              : "bg-white/[0.05] text-slate-300 hover:bg-white/[0.08]"
                          }`}
                        >
                          {tab.label}
                        </button>
                      ))}
                    </div>

                    <div className="max-h-[430px] overflow-y-auto p-2">
                      {!isLoggedIn ? (
                        <button
                          type="button"
                          onClick={handleOpenLogin}
                          className="flex w-full items-center justify-center rounded-[16px] bg-white/[0.05] px-4 py-6 text-sm text-slate-300"
                        >
                          Đăng nhập để xem thông báo
                        </button>
                      ) : notificationsLoading ? (
                        <div className="flex items-center justify-center gap-2 px-4 py-8 text-sm text-slate-300">
                          <Loader2 className="h-4 w-4 animate-spin" />
                          Đang tải thông báo...
                        </div>
                      ) : filteredNotifications.length === 0 ? (
                        <div className="px-4 py-8 text-sm text-slate-400">
                          Chưa có thông báo nào.
                        </div>
                      ) : (
                        <div className="space-y-2">
                          {filteredNotifications.map((item) => {
                            const tone = getNotificationTone(item.level);

                            return (
                              <button
                                key={item.id}
                                type="button"
                                onClick={async () => {
                                  try {
                                    if (!item.is_read) {
                                      await markNotificationRead(item.id);
                                      setNotifications((prev) =>
                                        prev.map((x) =>
                                          x.id === item.id ? { ...x, is_read: true } : x
                                        )
                                      );
                                      setUnreadCount((prev) => Math.max(0, prev - 1));
                                    }

                                    setOpenNotifications(false);

                                    if (item.href) {
                                      router.push(item.href);
                                    }
                                  } catch (err) {
                                    const message =
                                      err instanceof Error
                                        ? err.message
                                        : "Không mở được thông báo";
                                    if (isAuthExpiredMessage(message)) {
                                      handleExpiredSession(pathname || "/", message);
                                      return;
                                    }
                                    showAppToast(message, "error");
                                  }
                                }}
                                className={`w-full rounded-[16px] px-4 py-3 text-left transition ${
                                  item.is_read
                                    ? "bg-white/[0.03] hover:bg-white/[0.06]"
                                    : tone.unreadWrap
                                }`}
                              >
                                <div className="flex items-start gap-3">
                                  <div
                                    className={`mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full ${tone.iconWrap}`}
                                  >
                                    {getNotificationIcon(item.type, item.level)}
                                  </div>

                                  <div className="min-w-0 flex-1">
                                    <div className="flex items-start justify-between gap-3">
                                      <div className="line-clamp-1 text-sm font-semibold text-white">
                                        {item.title}
                                      </div>
                                      {!item.is_read ? (
                                        <span
                                          className={`mt-1 inline-flex h-2.5 w-2.5 shrink-0 rounded-full ${tone.dot}`}
                                        />
                                      ) : null}
                                    </div>

                                    <div className="mt-1 line-clamp-2 text-xs leading-5 text-slate-300">
                                      {item.message}
                                    </div>

                                    <div className="mt-2 flex items-center gap-2 text-[11px] text-slate-500">
                                      <span className="uppercase">
                                        {getNotificationGroupLabel(item.type)}
                                      </span>
                                      <span>•</span>
                                      <span>{formatNotificationTime(item.created_at)}</span>
                                    </div>
                                  </div>
                                </div>
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  </div>
                ) : null}
              </div>

              {isLoggedIn ? (
                <div className="relative hidden sm:block" ref={accountRef}>
                  <button
                    type="button"
                    onClick={() => {
                      setOpenNotifications(false);
                      setOpenAccountMenu((prev) => !prev);
                    }}
                    className="flex h-11 items-center gap-2 rounded-full border border-white/10 bg-white/[0.06] px-4 backdrop-blur-[22px]"
                  >
                    <span className="max-w-[120px] truncate text-sm font-medium text-white">
                      {displayName}
                    </span>
                    <ChevronDown
                      className={`h-4 w-4 text-slate-300 transition ${
                        openAccountMenu ? "rotate-180" : ""
                      }`}
                    />
                  </button>

                  {openAccountMenu ? (
                    <div className="absolute right-0 top-[calc(100%+12px)] z-[120] w-[270px] rounded-[24px] border border-white/10 bg-[linear-gradient(180deg,rgba(20,34,54,0.96)_0%,rgba(11,21,34,0.94)_100%)] p-2 shadow-[0_20px_50px_rgba(0,0,0,0.35)] backdrop-blur-[28px]">
                      <div className="rounded-[18px] bg-white/[0.04] px-4 py-3">
                        <div className="flex items-center gap-3">
                          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-white/[0.08]">
                            <User2 className="h-5 w-5 text-slate-200" />
                          </div>
                          <div className="min-w-0">
                            <div className="truncate text-sm font-semibold text-white">
                              {displayName}
                            </div>
                            <div className="text-xs text-slate-400">
                              Vai trò: {displayRole || "--"}
                            </div>
                            <div className="mt-1 text-xs text-slate-400">
                              Hạn sử dụng còn lại: {remainingDaysText}
                            </div>
                          </div>
                        </div>
                      </div>

                      <div className="mt-2 space-y-1">
                        <Link
                          href="/account"
                          onClick={() => setOpenAccountMenu(false)}
                          className="flex w-full items-center gap-3 rounded-[16px] px-4 py-3 text-left text-sm text-slate-200 transition hover:bg-white/[0.06]"
                        >
                          <User2 className="h-4 w-4 text-slate-300" />
                          Tài khoản
                        </Link>

                        <button
                          type="button"
                          onClick={() => {
                            setOpenAccountMenu(false);
                            setOpenChangePassword(true);
                          }}
                          className="flex w-full items-center gap-3 rounded-[16px] px-4 py-3 text-left text-sm text-slate-200 transition hover:bg-white/[0.06]"
                        >
                          <KeyRound className="h-4 w-4 text-slate-300" />
                          Đổi mật khẩu
                        </button>

                        <button
                          type="button"
                          onClick={handleLogout}
                          className="flex w-full items-center gap-3 rounded-[16px] px-4 py-3 text-left text-sm text-rose-300 transition hover:bg-rose-400/[0.08]"
                        >
                          <LogOut className="h-4 w-4" />
                          Đăng xuất
                        </button>
                      </div>
                    </div>
                  ) : null}
                </div>
              ) : (
                <button
                  type="button"
                  onClick={handleOpenLogin}
                  className="hidden h-11 items-center gap-2 rounded-full border border-emerald-400/20 bg-emerald-400/12 px-4 text-sm font-medium text-emerald-300 backdrop-blur-[22px] sm:inline-flex"
                >
                  <LogIn className="h-4 w-4" />
                  Đăng nhập
                </button>
              )}

              <button
                type="button"
                onClick={() => setOpenMobileMenu(true)}
                className="flex h-11 w-11 items-center justify-center rounded-full border border-white/10 bg-white/[0.06] backdrop-blur-[22px] xl:hidden"
              >
                <Menu className="h-5 w-5 text-slate-200" />
              </button>
            </div>
          </div>

          {!openAccountMenu && !openNotifications && !openMobileMenu ? (
            <div className="mt-1 lg:hidden">
              <div className="rounded-[24px] border border-white/10 bg-[linear-gradient(180deg,rgba(255,255,255,0.08)_0%,rgba(255,255,255,0.02)_100%),linear-gradient(180deg,rgba(16,28,46,0.44)_0%,rgba(10,19,31,0.36)_100%)] px-3 py-3 shadow-[0_16px_40px_rgba(0,0,0,0.22)] backdrop-blur-[14px]">
                {isLoggedIn ? (
                  <StockSearchBox
                    compact
                    placeholder="Tìm mã cổ phiếu..."
                    onNavigateStart={(symbol) => setSearchLoadingSymbol(symbol)}
                    inputClassName="flex h-11 items-center gap-2 rounded-full border border-white/10 bg-white/[0.06] px-4 backdrop-blur-[22px]"
                  />
                ) : (
                  <button
                    type="button"
                    onClick={handleOpenLogin}
                    className="group flex h-11 w-full items-center gap-2 rounded-full border border-white/10 bg-white/[0.06] px-4 text-left"
                    title="Đăng nhập để mở khóa tìm kiếm"
                  >
                    <Search className="h-4 w-4 text-slate-400 transition group-hover:opacity-35" />
                    <span className="text-sm text-slate-400 transition group-hover:opacity-35">
                      Tìm mã cổ phiếu...
                    </span>
                    <span className="ml-auto inline-flex items-center gap-1 rounded-full bg-slate-950/65 px-2.5 py-1 text-[11px] font-medium text-white opacity-0 transition group-hover:opacity-100">
                      <Lock className="h-3.5 w-3.5 text-amber-300" />
                      Mở khóa
                    </span>
                  </button>
                )}
              </div>
            </div>
          ) : null}
        </div>
      </header>

      {openMobileMenu ? (
        <div className="fixed inset-0 z-[100] bg-black/45 backdrop-blur-sm xl:hidden">
          <div className="absolute inset-x-4 top-4 rounded-[30px] border border-white/10 bg-[linear-gradient(180deg,rgba(20,34,54,0.96)_0%,rgba(11,21,34,0.94)_100%)] p-4 shadow-[0_24px_60px_rgba(0,0,0,0.35)] backdrop-blur-[30px]">
            <div className="flex items-center justify-between">
              <div className="text-sm font-semibold text-white">Điều hướng</div>
              <button
                type="button"
                onClick={() => setOpenMobileMenu(false)}
                className="flex h-10 w-10 items-center justify-center rounded-full bg-white/[0.06]"
              >
                <X className="h-4 w-4 text-slate-200" />
              </button>
            </div>

            <div className="mt-4 space-y-2">
              {tabs.map((tab) => (
                <Link
                  key={tab.href}
                  href={tab.href}
                  onClick={() => setOpenMobileMenu(false)}
                  className={`block rounded-[20px] px-4 py-3 text-sm font-medium transition ${
                    isActive(tab.href)
                      ? "bg-white/[0.10] text-white"
                      : "text-slate-300 hover:bg-white/[0.06] hover:text-white"
                  }`}
                >
                  {tab.label}
                </Link>
              ))}
            </div>

            <div className="mt-4 rounded-[22px] bg-white/[0.04] p-3">
              {isLoggedIn ? (
                <>
                  <Link
                    href="/account"
                    onClick={() => setOpenMobileMenu(false)}
                    className="flex w-full items-center gap-3 rounded-[18px] px-3 py-3 text-left text-sm text-slate-200 transition hover:bg-white/[0.06]"
                  >
                    <User2 className="h-4 w-4 text-slate-300" />
                    Tài khoản
                  </Link>

                  <button
                    type="button"
                    onClick={() => {
                      setOpenMobileMenu(false);
                      setOpenChangePassword(true);
                    }}
                    className="mt-1 flex w-full items-center gap-3 rounded-[18px] px-3 py-3 text-left text-sm text-slate-200 transition hover:bg-white/[0.06]"
                  >
                    <KeyRound className="h-4 w-4 text-slate-300" />
                    Đổi mật khẩu
                  </button>

                  <button
                    type="button"
                    onClick={handleLogout}
                    className="mt-1 flex w-full items-center gap-3 rounded-[18px] px-3 py-3 text-left text-sm text-rose-300 transition hover:bg-rose-400/[0.08]"
                  >
                    <LogOut className="h-4 w-4" />
                    Đăng xuất
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  onClick={handleOpenLogin}
                  className="flex w-full items-center justify-center gap-2 rounded-[18px] bg-emerald-400/12 px-4 py-3 text-sm font-medium text-emerald-300"
                >
                  <LogIn className="h-4 w-4" />
                  Đăng nhập
                </button>
              )}
            </div>
          </div>
        </div>
      ) : null}

      <ChangePasswordModal
        open={openChangePassword}
        onClose={() => setOpenChangePassword(false)}
      />

      <LoginModal
        open={openLoginModal}
        onClose={handleCloseLogin}
        nextHref={nextHref}
      />

      {searchLoadingSymbol ? (
        <div className="pointer-events-none fixed inset-0 z-[150] flex items-center justify-center bg-black/35 backdrop-blur-sm">
          <div className="liquid-glass flex items-center gap-3 rounded-[24px] px-6 py-4 text-white">
            <Loader2 className="h-5 w-5 animate-spin" />
            Đang phân tích {searchLoadingSymbol}...
          </div>
        </div>
      ) : null}
    </>
  );
}