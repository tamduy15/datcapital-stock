"use client";

import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";

export type GlassSelectOption = {
  value: string;
  label: string;
};

export function GlassSelect({
  label,
  value,
  onChange,
  options,
  compact = false,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: GlassSelectOption[];
  compact?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);

  const selected =
    options.find((item) => item.value === value) ?? options[0] ?? null;

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      const target = event.target as Node;
      if (rootRef.current && !rootRef.current.contains(target)) {
        setOpen(false);
      }
    }

    function handleEscape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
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
    <div className="relative" ref={rootRef}>
      {!compact ? (
        <div className="mb-2 text-sm font-medium text-slate-200">{label}</div>
      ) : (
        <div className="mb-2 text-xs uppercase tracking-[0.14em] muted-text">
          {label}
        </div>
      )}

      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="input-glass flex h-12 w-full items-center justify-between rounded-[18px] px-4 text-sm text-white"
      >
        <span className="truncate">{selected?.label ?? "Chọn"}</span>
        <ChevronDown
          className={`h-4 w-4 text-slate-400 transition ${
            open ? "rotate-180" : ""
          }`}
        />
      </button>

      {open ? (
        <div className="absolute left-0 right-0 top-[calc(100%+10px)] z-[130] overflow-hidden rounded-[20px] border border-white/10 bg-[linear-gradient(180deg,rgba(20,34,54,0.96)_0%,rgba(11,21,34,0.94)_100%)] p-2 shadow-[0_20px_50px_rgba(0,0,0,0.35)] backdrop-blur-[28px]">
          <div className="max-h-64 overflow-y-auto">
            {options.map((item) => {
              const active = item.value === value;

              return (
                <button
                  key={item.value}
                  type="button"
                  onClick={() => {
                    onChange(item.value);
                    setOpen(false);
                  }}
                  className={`flex w-full items-center justify-between rounded-[14px] px-4 py-3 text-left text-sm transition ${
                    active
                      ? "bg-emerald-400/12 text-emerald-300"
                      : "text-slate-200 hover:bg-white/[0.06]"
                  }`}
                >
                  <span>{item.label}</span>
                  {active ? <Check className="h-4 w-4" /> : null}
                </button>
              );
            })}
          </div>
        </div>
      ) : null}
    </div>
  );
}