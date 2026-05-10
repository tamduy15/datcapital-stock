import type { NewsEventItem } from "@/types/dashboard";

export function NewsEventsPreview({
  marketEvents,
  marketSpecialEvents,
}: {
  marketEvents: NewsEventItem[];
  marketSpecialEvents: NewsEventItem[];
}) {
  const items = [...marketEvents, ...marketSpecialEvents].slice(0, 6);

  return (
    <div className="space-y-3">
      {items.map((item, index) => (
        <div key={`${item.title ?? "item"}-${index}`} className="rounded-[22px] bg-white/[0.05] px-4 py-4">
          <div className="flex items-start justify-between gap-4">
            <div>
              <div className="text-sm font-semibold text-white">
                {item.title ?? "Sự kiện thị trường"}
              </div>
              <div className="mt-2 text-sm leading-6 text-slate-400">
                {item.summary ?? "Dữ liệu sự kiện từ Vnstock."}
              </div>
            </div>

            {item.category ? (
              <div className="rounded-full bg-white/[0.06] px-3 py-1 text-[11px] font-medium text-slate-300">
                {item.category}
              </div>
            ) : null}
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-slate-500">
            {item.source ? <span>{item.source}</span> : null}
            {item.published_at ? <span>{item.published_at}</span> : null}
            {item.symbol ? <span>{item.symbol}</span> : null}
          </div>
        </div>
      ))}
    </div>
  );
}