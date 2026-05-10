"use client";

import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { changePassword } from "@/lib/api/auth-api";

export function ChangePasswordModal({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    function onEsc(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }

    if (open) {
      document.addEventListener("keydown", onEsc);
    }

    return () => {
      document.removeEventListener("keydown", onEsc);
    };
  }, [open, onClose]);

  useEffect(() => {
    if (!open) {
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setSubmitting(false);
      setError(null);
      setSuccess(null);
    }
  }, [open]);

  async function handleSubmit() {
    setError(null);
    setSuccess(null);

    if (!currentPassword || !newPassword || !confirmPassword) {
      setError("Vui lòng nhập đầy đủ thông tin.");
      return;
    }

    if (newPassword !== confirmPassword) {
      setError("Xác nhận mật khẩu mới chưa khớp.");
      return;
    }

    if (newPassword.trim().length < 6) {
      setError("Mật khẩu mới phải từ 6 ký tự trở lên.");
      return;
    }

    try {
      setSubmitting(true);
      await changePassword(currentPassword, newPassword);
      setSuccess("Đổi mật khẩu thành công.");
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đổi mật khẩu thất bại.");
    } finally {
      setSubmitting(false);
    }
  }

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[90] flex items-center justify-center bg-black/45 px-4 backdrop-blur-sm">
      <div className="liquid-glass w-full max-w-[520px] rounded-[32px] p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h3 className="text-2xl font-semibold text-white">Đổi mật khẩu</h3>
            <p className="mt-2 text-sm leading-6 soft-text">
              Cập nhật mật khẩu mới cho tài khoản của bạn.
            </p>
          </div>

          <button
            onClick={onClose}
            className="flex h-11 w-11 items-center justify-center rounded-full bg-white/[0.06] text-slate-200 transition hover:bg-white/[0.10]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-6 space-y-4">
          <Field
            label="Mật khẩu hiện tại"
            type="password"
            placeholder="Nhập mật khẩu hiện tại"
            value={currentPassword}
            onChange={setCurrentPassword}
          />
          <Field
            label="Mật khẩu mới"
            type="password"
            placeholder="Nhập mật khẩu mới"
            value={newPassword}
            onChange={setNewPassword}
          />
          <Field
            label="Xác nhận mật khẩu mới"
            type="password"
            placeholder="Nhập lại mật khẩu mới"
            value={confirmPassword}
            onChange={setConfirmPassword}
          />
        </div>

        {error ? (
          <div className="mt-4 rounded-[18px] bg-rose-400/10 px-4 py-3 text-sm text-rose-300">
            {error}
          </div>
        ) : null}

        {success ? (
          <div className="mt-4 rounded-[18px] bg-emerald-400/10 px-4 py-3 text-sm text-emerald-300">
            {success}
          </div>
        ) : null}

        <div className="mt-6 flex justify-end gap-3">
          <button
            onClick={onClose}
            className="input-glass rounded-full px-5 py-3 text-sm font-medium text-slate-200"
          >
            Hủy
          </button>

          <button
            onClick={handleSubmit}
            disabled={submitting}
            className="rounded-full bg-emerald-400 px-5 py-3 text-sm font-semibold text-slate-950 transition hover:bg-emerald-300 disabled:opacity-70"
          >
            {submitting ? "Đang cập nhật..." : "Cập nhật mật khẩu"}
          </button>
        </div>
      </div>
    </div>
  );
}

function Field({
  label,
  type,
  placeholder,
  value,
  onChange,
}: {
  label: string;
  type: string;
  placeholder: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="block">
      <div className="mb-2 text-sm font-medium text-slate-200">{label}</div>
      <input
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="input-glass h-13 w-full rounded-[20px] px-4 py-3 text-sm outline-none placeholder:text-slate-500"
      />
    </label>
  );
}