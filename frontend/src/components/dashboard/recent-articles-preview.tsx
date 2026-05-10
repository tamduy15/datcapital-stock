import type { RecentArticleItem } from "@/types/dashboard";

export function RecentArticlesPreview({
  articles,
}: {
  articles: RecentArticleItem[];
}) {
  return (
    <div className="space-y-3">
      {articles.map((item, index) => (
        <div
          key={`${item.url ?? "article"}-${index}`}
          className="rounded-[22px] bg-white/[0.05] px-4 py-4"
        >
          <div className="text-sm font-semibold leading-6 text-white">
            {item.title ?? "Bài báo thị trường"}
          </div>

          <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-slate-400">
            {item.published_at ? <span>{item.published_at}</span> : null}
            {item.source ? <span>{item.source}</span> : null}
          </div>

          {item.summary ? (
            <div className="mt-3 text-sm leading-6 text-slate-400">
              {item.summary}
            </div>
          ) : null}

          {item.url ? (
            <div className="mt-4">
              <a
                href={item.url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex rounded-full bg-white/[0.08] px-4 py-2 text-sm font-medium text-slate-100 transition hover:bg-white/[0.12]"
              >
                Xem chi tiết tại {item.source ?? "nguồn gốc"}
              </a>
            </div>
          ) : null}
        </div>
      ))}
    </div>
  );
}