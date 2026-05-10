"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { LockKeyhole, User2, X } from "lucide-react";
import { login } from "@/lib/api/auth-api";
import { setAccessToken } from "@/lib/auth-storage";
import { showAppToast } from "@/lib/app-toast";

export function LoginModal({
  open,
  onClose,
  nextHref = "/dashboard",
}: {
  open: boolean;
  onClose: () => void;
  nextHref?: string;
}) {
  const router = useRouter();

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!open) return;
    setUsername("");
    setPassword("");
    setError(null);
  }, [open]);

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

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);

    try {
      setSubmitting(true);
      const result = await login(username.trim(), password);
      setAccessToken(result.access_token);
      showAppToast("Đăng nhập thành công", "success");
      onClose();
      window.location.href = nextHref || "/dashboard";
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đăng nhập thất bại");
    } finally {
      setSubmitting(false);
    }
  }

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[150] flex items-center justify-center bg-black/45 px-4 backdrop-blur-sm">
      <div className="liquid-glass w-full max-w-[520px] rounded-[32px] p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h3 className="text-2xl font-semibold text-white">Đăng nhập</h3>
            <p className="mt-2 text-sm leading-6 soft-text">
              Đăng nhập để mở khóa các tính năng của hệ thống.
            </p>
          </div>

          <button
            onClick={onClose}
            className="flex h-11 w-11 items-center justify-center rounded-full bg-white/[0.06] text-slate-200 transition hover:bg-white/[0.10]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <Field
            label="Tên đăng nhập"
            value={username}
            onChange={setUsername}
            placeholder="Nhập username"
            icon={<User2 className="h-4 w-4 text-slate-400" />}
          />

          <Field
            label="Mật khẩu"
            value={password}
            onChange={setPassword}
            placeholder="Nhập mật khẩu"
            type="password"
            icon={<LockKeyhole className="h-4 w-4 text-slate-400" />}
          />

          {error ? (
            <div className="rounded-[18px] bg-rose-400/10 px-4 py-3 text-sm text-rose-300">
              {error}
            </div>
          ) : null}

          <div className="flex justify-end gap-3 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="input-glass rounded-full px-5 py-3 text-sm font-medium text-slate-200"
            >
              Hủy
            </button>

            <button
              type="submit"
              disabled={submitting}
              className="rounded-full bg-emerald-400 px-5 py-3 text-sm font-semibold text-slate-950 transition hover:bg-emerald-300 disabled:opacity-70"
            >
              {submitting ? "Đang đăng nhập..." : "Đăng nhập"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function Field({
  label,
  value,
  onChange,
  placeholder,
  type = "text",
  icon,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
  type?: string;
  icon: React.ReactNode;
}) {
  return (
    <label className="block">
      <div className="mb-2 text-sm font-medium text-slate-200">{label}</div>
      <div className="input-glass flex h-12 items-center gap-3 rounded-[20px] px-4">
        {icon}
        <input
          type={type}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          className="w-full bg-transparent text-sm text-white outline-none placeholder:text-slate-500"
        />
      </div>
    </label>
  );
}