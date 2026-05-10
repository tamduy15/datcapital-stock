"use client";

import { useEffect, useRef, useState } from "react";
import { CheckCircle2, Info, X, AlertTriangle } from "lucide-react";

type ToastType = "success" | "error" | "info";

type ToastItem = {
  id: number;
  message: string;
  type: ToastType;
  duration: number;
};

function getToastDuration(type: ToastType) {
  if (type === "error") return 7000;
  if (type === "success") return 4200;
  return 4200;
}

export function AppToastHost() {
  const [items, setItems] = useState<ToastItem[]>([]);
  const timersRef = useRef<Map<number, number>>(new Map());

  useEffect(() => {
    function removeToast(id: number) {
      const timer = timersRef.current.get(id);
      if (timer) {
        window.clearTimeout(timer);
        timersRef.current.delete(id);
      }

      setItems((prev) => prev.filter((x) => x.id !== id));
    }

    function startTimer(id: number, duration: number) {
      const oldTimer = timersRef.current.get(id);
      if (oldTimer) {
        window.clearTimeout(oldTimer);
      }

      const timer = window.setTimeout(() => {
        timersRef.current.delete(id);
        setItems((prev) => prev.filter((x) => x.id !== id));
      }, duration);

      timersRef.current.set(id, timer);
    }

    function onToast(event: Event) {
      const custom = event as CustomEvent<{
        message: string;
        type?: ToastType;
      }>;

      const type = custom.detail?.type ?? "info";
      const message = custom.detail?.message?.trim();

      if (!message) return;

      const id = Date.now() + Math.floor(Math.random() * 1000);
      const duration = getToastDuration(type);

      setItems((prev) => [
        ...prev,
        {
          id,
          message,
          type,
          duration,
        },
      ]);

      startTimer(id, duration);
    }

    window.addEventListener("app-toast", onToast as EventListener);

    return () => {
      window.removeEventListener("app-toast", onToast as EventListener);

      for (const timer of timersRef.current.values()) {
        window.clearTimeout(timer);
      }
      timersRef.current.clear();
    };
  }, []);

  function removeToast(id: number) {
    const timer = timersRef.current.get(id);
    if (timer) {
      window.clearTimeout(timer);
      timersRef.current.delete(id);
    }

    setItems((prev) => prev.filter((x) => x.id !== id));
  }

  function pauseToast(id: number) {
    const timer = timersRef.current.get(id);
    if (timer) {
      window.clearTimeout(timer);
      timersRef.current.delete(id);
    }
  }

  function resumeToast(id: number, duration: number) {
    const timer = window.setTimeout(() => {
      timersRef.current.delete(id);
      setItems((prev) => prev.filter((x) => x.id !== id));
    }, duration);

    timersRef.current.set(id, timer);
  }

  return (
    <div className="pointer-events-none fixed right-4 top-24 z-[140] flex w-[min(92vw,380px)] flex-col gap-3">
      {items.map((item) => {
        const tone =
          item.type === "success"
            ? {
                wrap: "border-emerald-400/20 bg-emerald-400/12 text-emerald-200",
                iconWrap: "bg-emerald-400/14 text-emerald-300",
                Icon: CheckCircle2,
              }
            : item.type === "error"
              ? {
                  wrap: "border-rose-400/20 bg-rose-400/12 text-rose-100",
                  iconWrap: "bg-rose-400/14 text-rose-300",
                  Icon: AlertTriangle,
                }
              : {
                  wrap: "border-white/10 bg-white/[0.08] text-slate-100",
                  iconWrap: "bg-white/[0.08] text-slate-300",
                  Icon: Info,
                };

        const Icon = tone.Icon;

        return (
          <div
            key={item.id}
            onMouseEnter={() => pauseToast(item.id)}
            onMouseLeave={() => resumeToast(item.id, 2200)}
            className={`pointer-events-auto rounded-[22px] border px-4 py-3 shadow-[0_18px_40px_rgba(0,0,0,0.28)] backdrop-blur-[24px] ${tone.wrap}`}
          >
            <div className="flex items-start gap-3">
              <div
                className={`mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full ${tone.iconWrap}`}
              >
                <Icon className="h-4.5 w-4.5" />
              </div>

              <div className="min-w-0 flex-1">
                <div className="pr-2 text-sm font-medium leading-6">
                  {item.message}
                </div>
              </div>

              <button
                type="button"
                onClick={() => removeToast(item.id)}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-black/10 text-current/75 transition hover:bg-black/15 hover:text-current"
                aria-label="Đóng thông báo"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>
        );
      })}
    </div>
  );
}