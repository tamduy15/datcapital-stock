"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  CalendarClock,
  KeyRound,
  Lock,
  Pencil,
  Plus,
  RefreshCcw,
  Search,
  Shield,
  Trash2,
  Unlock,
  X,
} from "lucide-react";
import { PageShell } from "@/components/layout/page-shell";
import { getMe, logout, type AuthUser } from "@/lib/api/auth-api";
import {
  createAdminUser,
  deleteAdminUser,
  extendAdminUser,
  getAdminUsers,
  resetAdminUserPassword,
  toggleAdminUserActive,
  updateAdminUser,
  type AdminUserItem,
} from "@/lib/api/admin-users-api";
import { clearAccessToken } from "@/lib/auth-storage";
import { handleExpiredSession, isAuthExpiredMessage } from "@/lib/auth-session";
import { showAppToast } from "@/lib/app-toast";
import { GlassSelect } from "@/components/ui/glass-select";
import {
  getAdminNotificationHistory,
  sendAdminNotification,
  type AdminSentNotificationItem,
} from "@/lib/api/admin-notifications-api";

type DurationUnit = "day" | "week" | "month" | "year";
type RoleFilter = "all" | "admin" | "customer";
type StatusFilter = "all" | "Hoạt động" | "Hết hạn" | "Bị khóa";
type ExpiryFilter = "all" | "expiring_7" | "expiring_30";

const DURATION_OPTIONS: { value: DurationUnit; label: string }[] = [
  { value: "day", label: "Ngày" },
  { value: "week", label: "Tuần" },
  { value: "month", label: "Tháng" },
  { value: "year", label: "Năm" },
];

export default function AccountPage() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [adminUsers, setAdminUsers] = useState<AdminUserItem[]>([]);
  const [adminLoading, setAdminLoading] = useState(false);
  const [adminError, setAdminError] = useState<string | null>(null);

  const [searchTerm, setSearchTerm] = useState("");
  const [roleFilter, setRoleFilter] = useState<RoleFilter>("all");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [expiryFilter, setExpiryFilter] = useState<ExpiryFilter>("all");

  const [createOpen, setCreateOpen] = useState(false);
  const [editUser, setEditUser] = useState<AdminUserItem | null>(null);
  const [resetPasswordUser, setResetPasswordUser] = useState<AdminUserItem | null>(null);
  const [extendUser, setExtendUser] = useState<AdminUserItem | null>(null);
  const [deleteUser, setDeleteUser] = useState<AdminUserItem | null>(null);
  const [toggleUser, setToggleUser] = useState<AdminUserItem | null>(null);
  const [confirmResetUser, setConfirmResetUser] = useState<AdminUserItem | null>(null);

  const [sendNotificationOpen, setSendNotificationOpen] = useState(false);

  const [sentNotifications, setSentNotifications] = useState<AdminSentNotificationItem[]>([]);
  const [sentNotificationsLoading, setSentNotificationsLoading] = useState(false);
  const [sentNotificationsError, setSentNotificationsError] = useState<string | null>(null);

  const isAdmin = user?.role === "admin";

  useEffect(() => {
    let mounted = true;

    async function load() {
      try {
        setLoading(true);
        const result = await getMe();
        if (!mounted) return;
        setUser(result);
      } catch (err) {
        if (!mounted) return;

        const message =
          err instanceof Error ? err.message : "Không tải được tài khoản";

        if (isAuthExpiredMessage(message)) {
          handleExpiredSession("/account", message);
          return;
        }

        setError(message);
      } finally {
        if (mounted) setLoading(false);
      }
    }

    load();

    return () => {
      mounted = false;
    };
  }, []);

  async function loadSentNotifications() {
    try {
      setSentNotificationsLoading(true);
      setSentNotificationsError(null);
      const result = await getAdminNotificationHistory(30);
      setSentNotifications(result.items ?? []);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Không tải được lịch sử thông báo";

      if (isAuthExpiredMessage(message)) {
        handleExpiredSession("/account", message);
        return;
      }

      setSentNotificationsError(message);
    } finally {
      setSentNotificationsLoading(false);
    }
  }

  async function loadAdminUsers() {
    try {
      setAdminLoading(true);
      setAdminError(null);
      const result = await getAdminUsers();
      setAdminUsers(result.items ?? []);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Không tải được danh sách tài khoản";

      if (isAuthExpiredMessage(message)) {
        handleExpiredSession("/account", message);
        return;
      }

      setAdminError(message);
    } finally {
      setAdminLoading(false);
    }
  }

  useEffect(() => {
    if (isAdmin) {
      loadAdminUsers();
      loadSentNotifications();
    }
  }, [isAdmin]);

  async function handleLogout() {
    try {
      await logout();
    } catch {
      // bỏ qua lỗi logout backend
    }

    clearAccessToken();
    window.location.href = "/";
  }

  const filteredAdminUsers = useMemo(() => {
    let items = [...adminUsers];

    const keyword = searchTerm.trim().toLowerCase();
    if (keyword) {
      items = items.filter((item) => {
        const haystack = [
          item.full_name ?? "",
          item.username ?? "",
          item.phone ?? "",
        ]
          .join(" ")
          .toLowerCase();

        return haystack.includes(keyword);
      });
    }

    if (roleFilter !== "all") {
      items = items.filter((item) => (item.role ?? "") === roleFilter);
    }

    if (statusFilter !== "all") {
      items = items.filter((item) => item.status_label === statusFilter);
    }

    if (expiryFilter !== "all") {
      items = items.filter((item) => isExpiringSoon(item.expires_at, expiryFilter));
    }

    items.sort((a, b) => {
      const aRank = getSortRank(a);
      const bRank = getSortRank(b);

      if (aRank !== bRank) return aRank - bRank;

      const aTime = getExpiryTimestamp(a.expires_at);
      const bTime = getExpiryTimestamp(b.expires_at);

      return aTime - bTime;
    });

    return items;
  }, [adminUsers, searchTerm, roleFilter, statusFilter, expiryFilter]);

  const stats = useMemo(() => {
    return {
      total: adminUsers.length,
      active: adminUsers.filter((x) => x.status_label === "Hoạt động").length,
      expired: adminUsers.filter((x) => x.status_label === "Hết hạn").length,
      locked: adminUsers.filter((x) => x.status_label === "Bị khóa").length,
      expiring7: adminUsers.filter((x) => isExpiringSoon(x.expires_at, "expiring_7")).length,
    };
  }, [adminUsers]);

  return (
    <PageShell
      title="Tài khoản"
      description="Thông tin tài khoản hiện tại, vai trò sử dụng và trạng thái hoạt động."
    >
      <section className="liquid-glass rounded-[30px] p-6">
        {loading ? (
          <div className="text-sm text-slate-300">Đang tải thông tin tài khoản...</div>
        ) : error ? (
          <div className="space-y-4">
            <div className="rounded-[18px] bg-rose-400/10 px-4 py-3 text-sm text-rose-300">
              {error}
            </div>
          </div>
        ) : user ? (
          <>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              <InfoCard label="Họ tên" value={user.full_name ?? "--"} />
              <InfoCard label="Username" value={user.username} />
              <InfoCard label="Vai trò" value={user.role ?? "--"} />
              <InfoCard label="Số điện thoại" value={user.phone ?? "--"} />
              <InfoCard
                label="Hạn dùng"
                value={formatDateTime(user.expires_at) ?? "Không giới hạn"}
              />
              <InfoCard
                label="Trạng thái"
                value={user.is_active ? "Đang hoạt động" : "Đã khóa"}
              />
            </div>

            <div className="mt-6 flex flex-wrap gap-3">
              <Link
                href="/dashboard"
                className="rounded-full bg-emerald-400 px-4 py-2 text-sm font-semibold text-slate-950"
              >
                Vào Dashboard
              </Link>

              <button
                type="button"
                onClick={handleLogout}
                className="rounded-full bg-white/[0.06] px-4 py-2 text-sm text-slate-200"
              >
                Đăng xuất
              </button>
            </div>
          </>
        ) : null}
      </section>

      {isAdmin ? (
        <section className="liquid-glass rounded-[30px] p-6">
          <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
            <div>
              <div className="inline-flex items-center gap-2 rounded-full bg-emerald-400/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-emerald-300">
                <Shield className="h-3.5 w-3.5" />
                Quản trị tài khoản
              </div>
              <h2 className="mt-3 text-2xl font-semibold text-white">
                Quản lý người dùng hệ thống
              </h2>
              <p className="mt-1 text-sm soft-text">
                Tạo, sửa, gia hạn, khóa hoặc xóa tài khoản ngay trong trang account.
              </p>
            </div>

            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={loadAdminUsers}
                className="inline-flex items-center gap-2 rounded-full bg-white/[0.06] px-4 py-2 text-sm text-slate-200"
              >
                <RefreshCcw className="h-4 w-4" />
                Tải lại
              </button>

              <button
                type="button"
                onClick={() => setCreateOpen(true)}
                className="inline-flex items-center gap-2 rounded-full bg-emerald-400 px-4 py-2 text-sm font-semibold text-slate-950"
              >
                <Plus className="h-4 w-4" />
                Tạo tài khoản
              </button>

              <button
                type="button"
                onClick={() => setSendNotificationOpen(true)}
                className="inline-flex items-center gap-2 rounded-full bg-white/[0.06] px-4 py-2 text-sm text-slate-200"
              >
                <Shield className="h-4 w-4" />
                Gửi thông báo
              </button>
            </div>
          </div>

          <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-5">
            <MiniStatCard label="Tổng tài khoản" value={String(stats.total)} />
            <MiniStatCard label="Đang hoạt động" value={String(stats.active)} />
            <MiniStatCard label="Hết hạn" value={String(stats.expired)} />
            <MiniStatCard label="Bị khóa" value={String(stats.locked)} />
            <MiniStatCard label="Sắp hết hạn 7 ngày" value={String(stats.expiring7)} />
          </div>

          <div className="mt-6 grid grid-cols-1 gap-4 xl:grid-cols-[1.2fr_0.8fr_0.8fr_0.8fr]">
            <div className="input-glass flex h-12 items-center gap-3 rounded-[18px] px-4">
              <Search className="h-4 w-4 text-slate-400" />
              <input
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Tìm theo tên, username hoặc SĐT..."
                className="w-full bg-transparent text-sm text-white outline-none placeholder:text-slate-500"
              />
            </div>

            <SelectField
              label="Vai trò"
              value={roleFilter}
              onChange={(value) => setRoleFilter(value as RoleFilter)}
              options={[
                { value: "all", label: "Tất cả vai trò" },
                { value: "admin", label: "admin" },
                { value: "customer", label: "customer" },
              ]}
              compact
            />

            <SelectField
              label="Trạng thái"
              value={statusFilter}
              onChange={(value) => setStatusFilter(value as StatusFilter)}
              options={[
                { value: "all", label: "Tất cả trạng thái" },
                { value: "Hoạt động", label: "Hoạt động" },
                { value: "Hết hạn", label: "Hết hạn" },
                { value: "Bị khóa", label: "Bị khóa" },
              ]}
              compact
            />

            <SelectField
              label="Hạn dùng"
              value={expiryFilter}
              onChange={(value) => setExpiryFilter(value as ExpiryFilter)}
              options={[
                { value: "all", label: "Tất cả hạn dùng" },
                { value: "expiring_7", label: "Sắp hết hạn 7 ngày" },
                { value: "expiring_30", label: "Sắp hết hạn 30 ngày" },
              ]}
              compact
            />
          </div>

          <div className="mt-6">
            {adminLoading ? (
              <div className="rounded-[22px] bg-white/[0.05] px-4 py-4 text-sm text-slate-300">
                Đang tải danh sách tài khoản...
              </div>
            ) : adminError ? (
              <div className="rounded-[22px] bg-rose-400/10 px-4 py-4 text-sm text-rose-300">
                {adminError}
              </div>
            ) : (
              <AdminUsersTable
                rows={filteredAdminUsers}
                currentUserId={user?.id ?? ""}
                onEdit={(item) => setEditUser(item)}
                onResetPassword={(item) => setConfirmResetUser(item)}
                onExtend={(item) => setExtendUser(item)}
                onToggleActive={(item) => setToggleUser(item)}
                onDelete={(item) => setDeleteUser(item)}
              />
            )}
          </div>
        </section>
      ) : null}

      <CreateUserModal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        onCreated={async (payload) => {
          try {
            await createAdminUser(payload);
            showAppToast("Đã tạo tài khoản mới", "success");
            setCreateOpen(false);
            await loadAdminUsers();
          } catch (err) {
            const message =
              err instanceof Error ? err.message : "Không tạo được tài khoản";
            if (isAuthExpiredMessage(message)) {
              handleExpiredSession("/account", message);
              return;
            }
            showAppToast(message, "error");
          }
        }}
      />

      <EditUserModal
        user={editUser}
        onClose={() => setEditUser(null)}
        onSaved={async (payload) => {
          if (!editUser) return;

          try {
            await updateAdminUser(editUser.id, payload);
            showAppToast("Đã cập nhật tài khoản", "success");
            setEditUser(null);
            await loadAdminUsers();
          } catch (err) {
            const message =
              err instanceof Error ? err.message : "Không cập nhật được tài khoản";
            if (isAuthExpiredMessage(message)) {
              handleExpiredSession("/account", message);
              return;
            }
            showAppToast(message, "error");
          }
        }}
      />

      <ResetPasswordModal
        user={resetPasswordUser}
        onClose={() => setResetPasswordUser(null)}
        onSaved={async (newPassword) => {
          if (!resetPasswordUser) return;

          try {
            await resetAdminUserPassword(resetPasswordUser.id, newPassword);
            showAppToast("Đã đặt lại mật khẩu", "success");
            setResetPasswordUser(null);
          } catch (err) {
            const message =
              err instanceof Error ? err.message : "Không đặt lại được mật khẩu";
            if (isAuthExpiredMessage(message)) {
              handleExpiredSession("/account", message);
              return;
            }
            showAppToast(message, "error");
          }
        }}
      />

      <ExtendUserModal
        user={extendUser}
        onClose={() => setExtendUser(null)}
        onSaved={async (payload) => {
          if (!extendUser) return;

          try {
            await extendAdminUser(extendUser.id, payload);
            showAppToast("Đã gia hạn tài khoản", "success");
            setExtendUser(null);
            await loadAdminUsers();
          } catch (err) {
            const message =
              err instanceof Error ? err.message : "Không gia hạn được tài khoản";
            if (isAuthExpiredMessage(message)) {
              handleExpiredSession("/account", message);
              return;
            }
            showAppToast(message, "error");
          }
        }}
      />

      <DeleteUserConfirmModal
        user={deleteUser}
        onClose={() => setDeleteUser(null)}
        onConfirm={async () => {
          if (!deleteUser) return;

          try {
            await deleteAdminUser(deleteUser.id);
            showAppToast("Đã xóa tài khoản", "success");
            setDeleteUser(null);
            await loadAdminUsers();
          } catch (err) {
            const message =
              err instanceof Error ? err.message : "Không xóa được tài khoản";
            if (isAuthExpiredMessage(message)) {
              handleExpiredSession("/account", message);
              return;
            }
            showAppToast(message, "error");
          }
        }}
      />
      <SendNotificationModal
        open={sendNotificationOpen}
        onClose={() => setSendNotificationOpen(false)}
        users={adminUsers}
        onSubmit={async (payload) => {
          try {
            await sendAdminNotification(payload);
            showAppToast("Đã gửi thông báo", "success");
            setSendNotificationOpen(false);
            await loadSentNotifications();
          } catch (err) {
            const message =
              err instanceof Error ? err.message : "Không gửi được thông báo";
            if (isAuthExpiredMessage(message)) {
              handleExpiredSession("/account", message);
              return;
            }
            showAppToast(message, "error");
          }
        }}
      />
      <ToggleUserConfirmModal
        user={toggleUser}
        onClose={() => setToggleUser(null)}
        onConfirm={async () => {
          if (!toggleUser) return;

          try {
            await toggleAdminUserActive(toggleUser.id);
            showAppToast("Đã cập nhật trạng thái tài khoản", "success");
            setToggleUser(null);
            await loadAdminUsers();
          } catch (err) {
            const message =
              err instanceof Error ? err.message : "Không đổi được trạng thái";
            if (isAuthExpiredMessage(message)) {
              handleExpiredSession("/account", message);
              return;
            }
            showAppToast(message, "error");
          }
        }}
      />

      <ResetPasswordConfirmModal
        user={confirmResetUser}
        onClose={() => setConfirmResetUser(null)}
        onConfirm={() => {
          if (!confirmResetUser) return;
          setResetPasswordUser(confirmResetUser);
          setConfirmResetUser(null);
        }}
      />
      {isAdmin ? (
        <section className="liquid-glass rounded-[30px] p-6">
          <div className="flex items-end justify-between gap-4">
            <div>
              <h2 className="text-2xl font-semibold text-white">Lịch sử thông báo đã gửi</h2>
              <p className="mt-1 text-sm soft-text">
                Theo dõi các thông báo admin đã gửi tới user.
              </p>
            </div>

            <button
              type="button"
              onClick={loadSentNotifications}
              className="inline-flex items-center gap-2 rounded-full bg-white/[0.06] px-4 py-2 text-sm text-slate-200"
            >
              <RefreshCcw className="h-4 w-4" />
              Tải lại
            </button>
          </div>

          <div className="mt-6">
            {sentNotificationsLoading ? (
              <div className="rounded-[22px] bg-white/[0.05] px-4 py-4 text-sm text-slate-300">
                Đang tải lịch sử thông báo...
              </div>
            ) : sentNotificationsError ? (
              <div className="rounded-[22px] bg-rose-400/10 px-4 py-4 text-sm text-rose-300">
                {sentNotificationsError}
              </div>
            ) : sentNotifications.length === 0 ? (
              <div className="rounded-[22px] bg-white/[0.05] px-4 py-4 text-sm text-slate-400">
                Chưa có thông báo nào được gửi.
              </div>
            ) : (
              <div className="space-y-3">
                {sentNotifications.map((item) => (
                  <div
                    key={item.id}
                    className="rounded-[22px] bg-white/[0.05] px-4 py-4"
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="min-w-0">
                        <div className="text-sm font-semibold text-white">{item.title}</div>
                        <div className="mt-1 text-sm leading-6 text-slate-300">
                          {item.message}
                        </div>
                        {item.href ? (
                          <div className="mt-2 text-xs text-cyan-300">{item.href}</div>
                        ) : null}
                      </div>

                      <div className="shrink-0">
                        <LevelBadge level={item.level} />
                      </div>
                    </div>

                    <div className="mt-3 text-xs text-slate-500">
                      {formatDateTime(item.created_at) || "--"}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      ) : null}
    </PageShell>
  );
}

function InfoCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[22px] bg-white/[0.05] p-4">
      <div className="text-[11px] uppercase tracking-[0.16em] muted-text">{label}</div>
      <div className="mt-2 text-base font-semibold text-white">{value}</div>
    </div>
  );
}

function MiniStatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[18px] bg-white/[0.05] px-4 py-4">
      <div className="text-[11px] uppercase tracking-[0.16em] muted-text">{label}</div>
      <div className="mt-2 text-xl font-semibold text-white">{value}</div>
    </div>
  );
}

function AdminUsersTable({
  rows,
  currentUserId,
  onEdit,
  onResetPassword,
  onExtend,
  onToggleActive,
  onDelete,
}: {
  rows: AdminUserItem[];
  currentUserId: string;
  onEdit: (item: AdminUserItem) => void;
  onResetPassword: (item: AdminUserItem) => void;
  onExtend: (item: AdminUserItem) => void;
  onToggleActive: (item: AdminUserItem) => void;
  onDelete: (item: AdminUserItem) => void;
}) {
  return (
    <div className="overflow-hidden rounded-[26px] bg-white/[0.04]">
      <div className="hidden grid-cols-[1.2fr_0.9fr_0.8fr_0.9fr_1fr_0.9fr_1fr] gap-4 border-b border-white/8 px-5 py-4 text-[11px] font-medium uppercase tracking-[0.18em] text-slate-400 xl:grid">
        <div>Tài khoản</div>
        <div>SĐT</div>
        <div>Vai trò</div>
        <div>Ngày đăng ký</div>
        <div>Hạn dùng</div>
        <div>Trạng thái</div>
        <div>Thao tác</div>
      </div>

      <div className="divide-y divide-white/6">
        {rows.map((item) => {
          const isSelf = item.id === currentUserId;

          return (
            <div key={item.id}>
              <div className="hidden grid-cols-[1.2fr_0.9fr_0.8fr_0.9fr_1fr_0.9fr_1fr] gap-4 px-5 py-4 xl:grid">
                <div>
                  <div className="text-sm font-semibold text-white">
                    {item.full_name || "--"}
                  </div>
                  <div className="mt-1 text-xs text-slate-400">{item.username}</div>
                </div>

                <div className="text-sm text-slate-200">{item.phone || "--"}</div>
                <div>
                  <RoleBadge role={item.role} />
                </div>
                <div className="text-sm text-slate-200">
                  {formatDateTime(item.created_at) || "--"}
                </div>
                <div className="text-sm text-slate-200">
                  {formatDateTime(item.expires_at) || "Không giới hạn"}
                  {isExpiringSoon(item.expires_at, "expiring_7") ? (
                    <div className="mt-1 text-xs text-amber-300">Sắp hết hạn 7 ngày</div>
                  ) : isExpiringSoon(item.expires_at, "expiring_30") ? (
                    <div className="mt-1 text-xs text-amber-200">Sắp hết hạn 30 ngày</div>
                  ) : null}
                </div>
                <div>
                  <StatusBadge label={item.status_label} />
                </div>

                <div className="flex flex-wrap gap-2">
                  <IconActionButton
                    title="Sửa"
                    onClick={() => onEdit(item)}
                    icon={<Pencil className="h-4 w-4" />}
                  />
                  <IconActionButton
                    title="Gia hạn"
                    onClick={() => onExtend(item)}
                    icon={<CalendarClock className="h-4 w-4" />}
                  />
                  <IconActionButton
                    title="Reset mật khẩu"
                    onClick={() => onResetPassword(item)}
                    icon={<KeyRound className="h-4 w-4" />}
                  />
                  <IconActionButton
                    title={item.is_active ? "Khóa tài khoản" : "Mở khóa tài khoản"}
                    onClick={() => onToggleActive(item)}
                    icon={
                      item.is_active ? (
                        <Lock className="h-4 w-4" />
                      ) : (
                        <Unlock className="h-4 w-4" />
                      )
                    }
                    disabled={isSelf}
                  />
                  <IconActionButton
                    title="Xóa tài khoản"
                    onClick={() => onDelete(item)}
                    icon={<Trash2 className="h-4 w-4" />}
                    tone="danger"
                    disabled={isSelf}
                  />
                </div>
              </div>

              <div className="space-y-3 px-4 py-4 xl:hidden">
                <div className="rounded-[18px] bg-white/[0.05] p-4">
                  <div className="text-sm font-semibold text-white">
                    {item.full_name || "--"}
                  </div>
                  <div className="mt-1 text-xs text-slate-400">{item.username}</div>

                  <div className="mt-3 grid grid-cols-2 gap-3 text-sm">
                    <MobileMeta label="SĐT" value={item.phone || "--"} />
                    <div>
                      <div className="text-[11px] muted-text">Vai trò</div>
                      <div className="mt-1">
                        <RoleBadge role={item.role} />
                      </div>
                    </div>
                    <MobileMeta
                      label="Ngày đăng ký"
                      value={formatDateTime(item.created_at) || "--"}
                    />
                    <MobileMeta
                      label="Hạn dùng"
                      value={formatDateTime(item.expires_at) || "Không giới hạn"}
                    />
                  </div>

                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <StatusBadge label={item.status_label} />
                    {isExpiringSoon(item.expires_at, "expiring_7") ? (
                      <span className="inline-flex rounded-full bg-amber-400/12 px-3 py-1 text-xs font-semibold text-amber-300">
                        Sắp hết hạn 7 ngày
                      </span>
                    ) : isExpiringSoon(item.expires_at, "expiring_30") ? (
                      <span className="inline-flex rounded-full bg-amber-300/12 px-3 py-1 text-xs font-semibold text-amber-200">
                        Sắp hết hạn 30 ngày
                      </span>
                    ) : null}
                  </div>

                  <div className="mt-4 flex flex-wrap gap-2">
                    <IconActionButton
                      title="Sửa"
                      onClick={() => onEdit(item)}
                      icon={<Pencil className="h-4 w-4" />}
                    />
                    <IconActionButton
                      title="Gia hạn"
                      onClick={() => onExtend(item)}
                      icon={<CalendarClock className="h-4 w-4" />}
                    />
                    <IconActionButton
                      title="Reset mật khẩu"
                      onClick={() => onResetPassword(item)}
                      icon={<KeyRound className="h-4 w-4" />}
                    />
                    <IconActionButton
                      title={item.is_active ? "Khóa tài khoản" : "Mở khóa tài khoản"}
                      onClick={() => onToggleActive(item)}
                      icon={
                        item.is_active ? (
                          <Lock className="h-4 w-4" />
                        ) : (
                          <Unlock className="h-4 w-4" />
                        )
                      }
                      disabled={isSelf}
                    />
                    <IconActionButton
                      title="Xóa tài khoản"
                      onClick={() => onDelete(item)}
                      icon={<Trash2 className="h-4 w-4" />}
                      tone="danger"
                      disabled={isSelf}
                    />
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {rows.length === 0 ? (
        <div className="px-5 py-6 text-sm text-slate-400">
          Không có tài khoản nào phù hợp với bộ lọc hiện tại.
        </div>
      ) : null}
    </div>
  );
}

function StatusBadge({ label }: { label: string }) {
  const cls =
    label === "Hoạt động"
      ? "bg-emerald-400/12 text-emerald-300"
      : label === "Hết hạn"
        ? "bg-amber-400/12 text-amber-300"
        : "bg-rose-400/12 text-rose-300";

  return (
    <span className={`inline-flex rounded-full px-3 py-1 text-xs font-semibold ${cls}`}>
      {label}
    </span>
  );
}

function RoleBadge({ role }: { role: string | null | undefined }) {
  const cleanRole = (role || "").toLowerCase();

  const cls =
    cleanRole === "admin"
      ? "bg-violet-400/12 text-violet-300"
      : "bg-cyan-400/12 text-cyan-300";

  return (
    <span className={`inline-flex rounded-full px-3 py-1 text-xs font-semibold ${cls}`}>
      {cleanRole || "--"}
    </span>
  );
}

function IconActionButton({
  title,
  onClick,
  icon,
  tone = "default",
  disabled = false,
}: {
  title: string;
  onClick: () => void;
  icon: React.ReactNode;
  tone?: "default" | "danger";
  disabled?: boolean;
}) {
  const cls =
    tone === "danger"
      ? "bg-rose-400/10 text-rose-300 hover:bg-rose-400/18"
      : "bg-white/[0.06] text-slate-200 hover:bg-white/[0.10]";

  return (
    <button
      type="button"
      title={title}
      disabled={disabled}
      onClick={onClick}
      className={`inline-flex h-9 w-9 items-center justify-center rounded-full transition ${cls} disabled:cursor-not-allowed disabled:opacity-45`}
    >
      {icon}
    </button>
  );
}

function MobileMeta({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="text-[11px] muted-text">{label}</div>
      <div className="mt-1 text-sm text-slate-200">{value}</div>
    </div>
  );
}

function BaseModal({
  open,
  title,
  description,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  description: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[150] flex items-center justify-center bg-black/45 px-4 backdrop-blur-sm">
      <div className="liquid-glass w-full max-w-[620px] rounded-[32px] p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h3 className="text-2xl font-semibold text-white">{title}</h3>
            <p className="mt-2 text-sm leading-6 soft-text">{description}</p>
          </div>

          <button
            onClick={onClose}
            className="flex h-11 w-11 items-center justify-center rounded-full bg-white/[0.06] text-slate-200 transition hover:bg-white/[0.10]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-6">{children}</div>
      </div>
    </div>
  );
}

function CreateUserModal({
  open,
  onClose,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: (payload: {
    full_name?: string | null;
    phone?: string | null;
    username: string;
    password: string;
    role: string;
    duration_value: number;
    duration_unit: DurationUnit;
  }) => Promise<void>;
}) {
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("customer");
  const [durationValue, setDurationValue] = useState("1");
  const [durationUnit, setDurationUnit] = useState<DurationUnit>("month");

  useEffect(() => {
    if (!open) return;
    setFullName("");
    setPhone("");
    setUsername("");
    setPassword("");
    setRole("customer");
    setDurationValue("1");
    setDurationUnit("month");
  }, [open]);

  return (
    <BaseModal
      open={open}
      onClose={onClose}
      title="Tạo tài khoản mới"
      description="Admin cấp tài khoản, mật khẩu và thời hạn sử dụng."
    >
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Field label="Tên" value={fullName} onChange={setFullName} />
        <Field label="SĐT" value={phone} onChange={setPhone} />
        <Field label="Username" value={username} onChange={setUsername} />
        <Field label="Mật khẩu" value={password} onChange={setPassword} type="password" />
        <SelectField
          label="Vai trò"
          value={role}
          onChange={setRole}
          options={[
            { value: "customer", label: "customer" },
            { value: "admin", label: "admin" },
          ]}
        />
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
        <Field
          label="Thời hạn"
          value={durationValue}
          onChange={setDurationValue}
          type="number"
        />
        <SelectField
          label="Đơn vị"
          value={durationUnit}
          onChange={(value) => setDurationUnit(value as DurationUnit)}
          options={DURATION_OPTIONS}
        />
      </div>

      <div className="mt-6 flex justify-end gap-3">
        <button
          type="button"
          onClick={onClose}
          className="rounded-full bg-white/[0.06] px-5 py-3 text-sm text-slate-200"
        >
          Hủy
        </button>
        <button
          type="button"
          onClick={() =>
            onCreated({
              full_name: fullName || null,
              phone: phone || null,
              username,
              password,
              role,
              duration_value: Number(durationValue || 0),
              duration_unit: durationUnit,
            })
          }
          className="rounded-full bg-emerald-400 px-5 py-3 text-sm font-semibold text-slate-950"
        >
          Tạo tài khoản
        </button>
      </div>
    </BaseModal>
  );
}

function EditUserModal({
  user,
  onClose,
  onSaved,
}: {
  user: AdminUserItem | null;
  onClose: () => void;
  onSaved: (payload: {
    full_name?: string | null;
    phone?: string | null;
    role: string;
    expires_at?: string | null;
    is_active: boolean;
  }) => Promise<void>;
}) {
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [role, setRole] = useState("customer");
  const [expiresAt, setExpiresAt] = useState("");
  const [isActive, setIsActive] = useState(true);

  useEffect(() => {
    if (!user) return;
    setFullName(user.full_name || "");
    setPhone(user.phone || "");
    setRole(user.role || "customer");
    setExpiresAt(user.expires_at || "");
    setIsActive(Boolean(user.is_active));
  }, [user]);

  return (
    <BaseModal
      open={Boolean(user)}
      onClose={onClose}
      title="Sửa tài khoản"
      description="Cập nhật thông tin, vai trò và trạng thái tài khoản."
    >
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Field label="Tên" value={fullName} onChange={setFullName} />
        <Field label="SĐT" value={phone} onChange={setPhone} />
        <SelectField
          label="Vai trò"
          value={role}
          onChange={setRole}
          options={[
            { value: "customer", label: "customer" },
            { value: "admin", label: "admin" },
          ]}
        />
        <Field
          label="Hạn dùng hiện tại"
          value={formatDateTime(expiresAt) || expiresAt || "Không giới hạn"}
          onChange={() => {}}
          disabled
        />
      </div>

      <label className="mt-4 flex items-center gap-3 text-sm text-slate-200">
        <input
          type="checkbox"
          checked={isActive}
          onChange={(e) => setIsActive(e.target.checked)}
        />
        Đang hoạt động
      </label>

      <div className="mt-6 flex justify-end gap-3">
        <button
          type="button"
          onClick={onClose}
          className="rounded-full bg-white/[0.06] px-5 py-3 text-sm text-slate-200"
        >
          Hủy
        </button>
        <button
          type="button"
          onClick={() =>
            onSaved({
              full_name: fullName || null,
              phone: phone || null,
              role,
              expires_at: expiresAt || null,
              is_active: isActive,
            })
          }
          className="rounded-full bg-emerald-400 px-5 py-3 text-sm font-semibold text-slate-950"
        >
          Lưu thay đổi
        </button>
      </div>
    </BaseModal>
  );
}

function ResetPasswordModal({
  user,
  onClose,
  onSaved,
}: {
  user: AdminUserItem | null;
  onClose: () => void;
  onSaved: (newPassword: string) => Promise<void>;
}) {
  const [newPassword, setNewPassword] = useState("");

  useEffect(() => {
    if (!user) return;
    setNewPassword("");
  }, [user]);

  return (
    <BaseModal
      open={Boolean(user)}
      onClose={onClose}
      title="Đặt lại mật khẩu"
      description={`Đặt mật khẩu mới cho ${user?.username ?? ""}.`}
    >
      <Field
        label="Mật khẩu mới"
        value={newPassword}
        onChange={setNewPassword}
        type="password"
      />

      <div className="mt-6 flex justify-end gap-3">
        <button
          type="button"
          onClick={onClose}
          className="rounded-full bg-white/[0.06] px-5 py-3 text-sm text-slate-200"
        >
          Hủy
        </button>
        <button
          type="button"
          onClick={() => onSaved(newPassword)}
          className="rounded-full bg-emerald-400 px-5 py-3 text-sm font-semibold text-slate-950"
        >
          Đặt lại mật khẩu
        </button>
      </div>
    </BaseModal>
  );
}

function ExtendUserModal({
  user,
  onClose,
  onSaved,
}: {
  user: AdminUserItem | null;
  onClose: () => void;
  onSaved: (payload: {
    duration_value: number;
    duration_unit: DurationUnit;
  }) => Promise<void>;
}) {
  const [durationValue, setDurationValue] = useState("1");
  const [durationUnit, setDurationUnit] = useState<DurationUnit>("month");

  useEffect(() => {
    if (!user) return;
    setDurationValue("1");
    setDurationUnit("month");
  }, [user]);

  return (
    <BaseModal
      open={Boolean(user)}
      onClose={onClose}
      title="Gia hạn tài khoản"
      description={`Cộng thêm thời hạn cho ${user?.username ?? ""} từ ngày hết hạn hiện tại.`}
    >
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Field
          label="Số lượng"
          value={durationValue}
          onChange={setDurationValue}
          type="number"
        />
        <SelectField
          label="Đơn vị"
          value={durationUnit}
          onChange={(value) => setDurationUnit(value as DurationUnit)}
          options={DURATION_OPTIONS}
        />
      </div>

      <div className="mt-6 flex justify-end gap-3">
        <button
          type="button"
          onClick={onClose}
          className="rounded-full bg-white/[0.06] px-5 py-3 text-sm text-slate-200"
        >
          Hủy
        </button>
        <button
          type="button"
          onClick={() =>
            onSaved({
              duration_value: Number(durationValue || 0),
              duration_unit: durationUnit,
            })
          }
          className="rounded-full bg-emerald-400 px-5 py-3 text-sm font-semibold text-slate-950"
        >
          Gia hạn
        </button>
      </div>
    </BaseModal>
  );
}

function DeleteUserConfirmModal({
  user,
  onClose,
  onConfirm,
}: {
  user: AdminUserItem | null;
  onClose: () => void;
  onConfirm: () => Promise<void>;
}) {
  const [submitting, setSubmitting] = useState(false);

  async function handleConfirm() {
    try {
      setSubmitting(true);
      await onConfirm();
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <BaseModal
      open={Boolean(user)}
      onClose={onClose}
      title="Xóa tài khoản"
      description={`Bạn có chắc muốn xóa tài khoản ${user?.username ?? ""}? Hành động này không thể hoàn tác.`}
    >
      <div className="rounded-[20px] bg-rose-400/10 px-4 py-4 text-sm leading-6 text-rose-200">
        Khi xóa tài khoản, các phiên đăng nhập và watchlist liên quan cũng sẽ bị xóa.
      </div>

      <div className="mt-6 flex justify-end gap-3">
        <button
          type="button"
          onClick={onClose}
          disabled={submitting}
          className="rounded-full bg-white/[0.06] px-5 py-3 text-sm text-slate-200 disabled:opacity-60"
        >
          Hủy
        </button>
        <button
          type="button"
          onClick={handleConfirm}
          disabled={submitting}
          className="rounded-full bg-rose-500 px-5 py-3 text-sm font-semibold text-white disabled:opacity-60"
        >
          {submitting ? "Đang xóa..." : "Xác nhận xóa"}
        </button>
      </div>
    </BaseModal>
  );
}

function ToggleUserConfirmModal({
  user,
  onClose,
  onConfirm,
}: {
  user: AdminUserItem | null;
  onClose: () => void;
  onConfirm: () => Promise<void>;
}) {
  const [submitting, setSubmitting] = useState(false);

  async function handleConfirm() {
    try {
      setSubmitting(true);
      await onConfirm();
    } finally {
      setSubmitting(false);
    }
  }

  const isActive = Boolean(user?.is_active);

  return (
    <BaseModal
      open={Boolean(user)}
      onClose={onClose}
      title={isActive ? "Khóa tài khoản" : "Mở khóa tài khoản"}
      description={
        isActive
          ? `Bạn có chắc muốn khóa tài khoản ${user?.username ?? ""}?`
          : `Bạn có chắc muốn mở khóa tài khoản ${user?.username ?? ""}?`
      }
    >
      <div className="rounded-[20px] bg-white/[0.05] px-4 py-4 text-sm leading-6 text-slate-200">
        {isActive
          ? "Tài khoản bị khóa sẽ không thể đăng nhập cho đến khi được mở lại."
          : "Tài khoản sẽ được đăng nhập lại bình thường nếu còn trong thời hạn sử dụng."}
      </div>

      <div className="mt-6 flex justify-end gap-3">
        <button
          type="button"
          onClick={onClose}
          disabled={submitting}
          className="rounded-full bg-white/[0.06] px-5 py-3 text-sm text-slate-200 disabled:opacity-60"
        >
          Hủy
        </button>
        <button
          type="button"
          onClick={handleConfirm}
          disabled={submitting}
          className={`rounded-full px-5 py-3 text-sm font-semibold disabled:opacity-60 ${
            isActive ? "bg-amber-400 text-slate-950" : "bg-emerald-400 text-slate-950"
          }`}
        >
          {submitting
            ? "Đang xử lý..."
            : isActive
              ? "Xác nhận khóa"
              : "Xác nhận mở"}
        </button>
      </div>
    </BaseModal>
  );
}

function ResetPasswordConfirmModal({
  user,
  onClose,
  onConfirm,
}: {
  user: AdminUserItem | null;
  onClose: () => void;
  onConfirm: () => void;
}) {
  return (
    <BaseModal
      open={Boolean(user)}
      onClose={onClose}
      title="Reset mật khẩu"
      description={`Bạn muốn đặt lại mật khẩu cho ${user?.username ?? ""}?`}
    >
      <div className="rounded-[20px] bg-white/[0.05] px-4 py-4 text-sm leading-6 text-slate-200">
        Sau khi xác nhận, hệ thống sẽ mở form nhập mật khẩu mới cho tài khoản này.
      </div>

      <div className="mt-6 flex justify-end gap-3">
        <button
          type="button"
          onClick={onClose}
          className="rounded-full bg-white/[0.06] px-5 py-3 text-sm text-slate-200"
        >
          Hủy
        </button>
        <button
          type="button"
          onClick={onConfirm}
          className="rounded-full bg-emerald-400 px-5 py-3 text-sm font-semibold text-slate-950"
        >
          Tiếp tục
        </button>
      </div>
    </BaseModal>
  );
}

function Field({
  label,
  value,
  onChange,
  placeholder,
  type = "text",
  disabled = false,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  type?: string;
  disabled?: boolean;
}) {
  return (
    <label className="block">
      <div className="mb-2 text-sm font-medium text-slate-200">{label}</div>
      <input
        type={type}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="input-glass h-12 w-full rounded-[18px] px-4 text-sm outline-none disabled:opacity-60"
      />
    </label>
  );
}

function SelectField({
  label,
  value,
  onChange,
  options,
  compact = false,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
  compact?: boolean;
}) {
  return (
    <GlassSelect
      label={label}
      value={value}
      onChange={onChange}
      options={options}
      compact={compact}
    />
  );
}

function TextAreaField({
  label,
  value,
  onChange,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
}) {
  return (
    <label className="block">
      <div className="mb-2 text-sm font-medium text-slate-200">{label}</div>
      <textarea
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        rows={4}
        className="input-glass w-full rounded-[18px] px-4 py-3 text-sm outline-none"
      />
    </label>
  );
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return null;

  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }

  return new Intl.DateTimeFormat("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(parsed);
}

function isExpiringSoon(
  expiresAt: string | null | undefined,
  mode: "expiring_7" | "expiring_30"
) {
  if (!expiresAt) return false;

  const parsed = new Date(expiresAt);
  if (Number.isNaN(parsed.getTime())) return false;

  const now = new Date();
  const diffMs = parsed.getTime() - now.getTime();
  if (diffMs < 0) return false;

  const diffDays = diffMs / (1000 * 60 * 60 * 24);

  if (mode === "expiring_7") return diffDays <= 7;
  return diffDays <= 30;
}
function getExpiryTimestamp(value: string | null | undefined) {
  if (!value) return Number.MAX_SAFE_INTEGER;

  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return Number.MAX_SAFE_INTEGER;

  return parsed.getTime();
}

function getSortRank(user: AdminUserItem) {
  if (user.status_label === "Hết hạn") return 0;
  if (isExpiringSoon(user.expires_at, "expiring_7")) return 1;
  if (isExpiringSoon(user.expires_at, "expiring_30")) return 2;
  if (user.status_label === "Bị khóa") return 4;
  return 3;
}

function SendNotificationModal({
  open,
  onClose,
  users,
  onSubmit,
}: {
  open: boolean;
  onClose: () => void;
  users: AdminUserItem[];
  onSubmit: (payload: {
    recipient_mode: "single" | "all";
    user_id?: string | null;
    title: string;
    message: string;
    href?: string | null;
    level: "info" | "success" | "warning" | "danger";
  }) => Promise<void>;
}) {
  const [recipientMode, setRecipientMode] = useState<"single" | "all">("single");
  const [userId, setUserId] = useState("");
  const [title, setTitle] = useState("");
  const [message, setMessage] = useState("");
  const [href, setHref] = useState("");
  const [level, setLevel] = useState<"info" | "success" | "warning" | "danger">("info");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!open) return;
    setRecipientMode("single");
    setUserId(users[0]?.id ?? "");
    setTitle("");
    setMessage("");
    setHref("");
    setLevel("info");
    setSubmitting(false);
  }, [open, users]);

  async function handleSubmit() {
    try {
      setSubmitting(true);
      await onSubmit({
        recipient_mode: recipientMode,
        user_id: recipientMode === "single" ? userId || null : null,
        title,
        message,
        href: href || null,
        level,
      });
    } finally {
      setSubmitting(false);
    }
  }

  const userOptions = users.map((item) => ({
    value: item.id,
    label: `${item.full_name || item.username} (${item.username})`,
  }));

  return (
    <BaseModal
      open={open}
      onClose={onClose}
      title="Gửi thông báo"
      description="Admin có thể gửi thông báo cho một user cụ thể hoặc toàn bộ user đang hoạt động."
    >
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <SelectField
          label="Đối tượng nhận"
          value={recipientMode}
          onChange={(value) => setRecipientMode(value as "single" | "all")}
          options={[
            { value: "single", label: "Một user" },
            { value: "all", label: "Toàn bộ user" },
          ]}
        />

        <SelectField
          label="Mức độ"
          value={level}
          onChange={(value) =>
            setLevel(value as "info" | "success" | "warning" | "danger")
          }
          options={[
            { value: "info", label: "Info" },
            { value: "success", label: "Success" },
            { value: "warning", label: "Warning" },
            { value: "danger", label: "Danger" },
          ]}
        />
      </div>

      {recipientMode === "single" ? (
        <div className="mt-4">
          <SelectField
            label="Người nhận"
            value={userId}
            onChange={setUserId}
            options={userOptions}
          />
        </div>
      ) : null}

      <div className="mt-4 grid grid-cols-1 gap-4">
        <Field label="Tiêu đề" value={title} onChange={setTitle} />
        <TextAreaField label="Nội dung" value={message} onChange={setMessage} />
        <Field
          label="Link điều hướng"
          value={href}
          onChange={setHref}
          placeholder="/account hoặc /news"
        />
      </div>

      <div className="mt-6 flex justify-end gap-3">
        <button
          type="button"
          onClick={onClose}
          disabled={submitting}
          className="rounded-full bg-white/[0.06] px-5 py-3 text-sm text-slate-200 disabled:opacity-60"
        >
          Hủy
        </button>
        <button
          type="button"
          onClick={handleSubmit}
          disabled={submitting}
          className="rounded-full bg-emerald-400 px-5 py-3 text-sm font-semibold text-slate-950 disabled:opacity-60"
        >
          {submitting ? "Đang gửi..." : "Gửi thông báo"}
        </button>
      </div>
    </BaseModal>
  );
}

function LevelBadge({
  level,
}: {
  level: "info" | "success" | "warning" | "danger";
}) {
  const cls =
    level === "success"
      ? "bg-emerald-400/12 text-emerald-300"
      : level === "warning"
        ? "bg-amber-400/12 text-amber-300"
        : level === "danger"
          ? "bg-rose-400/12 text-rose-300"
          : "bg-cyan-400/12 text-cyan-300";

  return (
    <span className={`inline-flex rounded-full px-3 py-1 text-xs font-semibold ${cls}`}>
      {level}
    </span>
  );
}