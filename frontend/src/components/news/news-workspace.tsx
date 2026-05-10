"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { CalendarDays, Newspaper, Search } from "lucide-react";
import type { NewsArticle } from "@/types/news";

type SourceKey = "all" | string;

export function NewsWorkspace({
  articles,
}: {
  articles: NewsArticle[];
}) {
  const [source, setSource] = useState<SourceKey>("all");
  const [keyword, setKeyword] = useState("");

  const sources = useMemo(() => {
    const items = Array.from(
      new Set(
        articles
          .map((item) => item.source?.trim())
          .filter((item): item is string => Boolean(item))
      )
    );
    return ["all", ...items];
  }, [articles]);

  const filtered = useMemo(() => {
    const q = keyword.trim().toLowerCase();

    return articles.filter((article) => {
      const matchSource = source === "all" || article.source === source;
      const haystack = [
        article.title ?? "",
        article.summary ?? "",
        article.category ?? "",
        article.source ?? "",
      ]
        .join(" ")
        .toLowerCase();

      const matchKeyword = !q || haystack.includes(q);
      return matchSource && matchKeyword;
    });
  }, [articles, source, keyword]);

  const hero = filtered[0] ?? null;
  const secondary = filtered.slice(1, 5);
  const remaining = filtered.slice(5);

  return (
    <div className="space-y-6">
      <section className="liquid-glass rounded-[28px] p-5">
        <div className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between">
          <div>
            <h2 className="text-xl font-semibold text-white">Bộ lọc tin tức</h2>
            <p className="mt-1 text-sm soft-text">
              Lọc nhanh theo nguồn và tìm kiếm theo tiêu đề hoặc nội dung tóm tắt.
            </p>
          </div>

          <div className="rounded-full bg-white/[0.06] px-4 py-2 text-sm text-slate-300">
            {filtered.length} bài viết
          </div>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-4 xl:grid-cols-[1fr_auto]">
          <div className="input-glass flex h-12 items-center gap-3 rounded-[20px] px-4">
            <Search className="h-4 w-4 text-slate-400" />
            <input
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
              placeholder="Tìm theo tiêu đề, tóm tắt, nguồn..."
              className="w-full bg-transparent text-sm text-white outline-none placeholder:text-slate-500"
            />
          </div>

          <div className="flex flex-wrap gap-2">
            {sources.map((item) => {
              const active = source === item;
              const label = item === "all" ? "Tất cả" : item;

              return (
                <button
                  key={item}
                  type="button"
                  onClick={() => setSource(item)}
                  className={`rounded-full px-4 py-2 text-sm font-medium transition ${
                    active
                      ? "bg-white/[0.12] text-white"
                      : "bg-white/[0.05] text-slate-300 hover:bg-white/[0.08]"
                  }`}
                >
                  {label}
                </button>
              );
            })}
          </div>
        </div>
      </section>

      {hero ? (
        <section className="grid grid-cols-1 gap-5 xl:grid-cols-[1.15fr_0.85fr]">
          <HeroNewsCard article={hero} />

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-1">
            {secondary.length ? (
              secondary.map((article, index) => (
                <CompactNewsCard
                  key={`${article.url ?? "secondary"}-${index}`}
                  article={article}
                />
              ))
            ) : (
              <EmptyNewsCard text="Chưa có thêm bài viết nổi bật theo bộ lọc hiện tại." />
            )}
          </div>
        </section>
      ) : (
        <EmptyNewsCard text="Không tìm thấy bài viết nào khớp với bộ lọc hiện tại." />
      )}

      <section className="liquid-glass rounded-[30px] p-6">
        <div className="flex flex-col gap-2 md:flex-row md:items-end md:justify-between">
          <div>
            <h2 className="text-2xl font-semibold text-white">Dòng tin mới</h2>
            <p className="mt-1 text-sm soft-text">
              Danh sách bài viết mới nhất, có thể mở trực tiếp tại nguồn gốc.
            </p>
          </div>

          <div className="inline-flex items-center gap-2 rounded-full bg-white/[0.06] px-4 py-2 text-sm text-slate-300">
            <Newspaper className="h-4 w-4" />
            {remaining.length} bài trong danh sách
          </div>
        </div>

        <div className="mt-6 grid grid-cols-1 gap-4 xl:grid-cols-2">
          {remaining.length ? (
            remaining.map((article, index) => (
              <ArticleRowCard
                key={`${article.url ?? "article"}-${index}`}
                article={article}
              />
            ))
          ) : (
            <EmptyNewsCard text="Không còn bài viết nào ngoài nhóm nổi bật." />
          )}
        </div>
      </section>
    </div>
  );
}

function HeroNewsCard({ article }: { article: NewsArticle }) {
  return (
    <article className="liquid-glass overflow-hidden rounded-[30px]">
      <NewsImage
        src={article.image_url}
        alt={article.title ?? "Bài báo nổi bật"}
        className="h-[280px] w-full object-cover md:h-[360px]"
      />

      <div className="p-6 md:p-7">
        <MetaLine article={article} />

        <h2 className="mt-4 text-2xl font-semibold leading-tight text-white md:text-3xl">
          {article.title ?? "Bài báo nổi bật"}
        </h2>

        <p className="mt-4 text-sm leading-7 text-slate-300 md:text-base">
          {article.summary ?? "Chưa có phần tóm tắt cho bài viết này."}
        </p>

        {article.url ? (
          <div className="mt-6">
            <Link
              href={article.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center rounded-full bg-emerald-400 px-5 py-3 text-sm font-semibold text-slate-950 transition hover:bg-emerald-300"
            >
              Đọc tại nguồn
            </Link>
          </div>
        ) : null}
      </div>
    </article>
  );
}

function CompactNewsCard({ article }: { article: NewsArticle }) {
  return (
    <article className="liquid-glass overflow-hidden rounded-[24px]">
      <NewsImage
        src={article.image_url}
        alt={article.title ?? "Tin nổi bật"}
        className="h-[160px] w-full object-cover"
      />

      <div className="p-4">
        <MetaLine article={article} compact />

        <h3 className="mt-3 text-lg font-semibold leading-7 text-white">
          {article.title ?? "Tin nổi bật"}
        </h3>

        <p className="mt-2 line-clamp-3 text-sm leading-6 text-slate-400">
          {article.summary ?? "Chưa có phần tóm tắt cho bài viết này."}
        </p>

        {article.url ? (
          <div className="mt-4">
            <Link
              href={article.url}
              target="_blank"
              rel="noreferrer"
              className="text-sm font-medium text-emerald-300 transition hover:text-emerald-200"
            >
              Mở bài viết
            </Link>
          </div>
        ) : null}
      </div>
    </article>
  );
}

function ArticleRowCard({ article }: { article: NewsArticle }) {
  return (
    <article className="rounded-[24px] bg-white/[0.05] p-4 transition hover:bg-white/[0.07]">
      <div className="flex gap-4">
        <NewsImage
          src={article.image_url}
          alt={article.title ?? "Tin tức"}
          className="h-[110px] w-[140px] shrink-0 rounded-[18px] object-cover"
          fallbackClassName="h-[110px] w-[140px] shrink-0 rounded-[18px]"
        />

        <div className="min-w-0 flex-1">
          <MetaLine article={article} compact />

          <h3 className="mt-2 text-lg font-semibold leading-7 text-white">
            {article.title ?? "Tin tức thị trường"}
          </h3>

          <p className="mt-2 line-clamp-3 text-sm leading-6 text-slate-400">
            {article.summary ?? "Chưa có phần tóm tắt cho bài viết này."}
          </p>

          {article.url ? (
            <div className="mt-3">
              <Link
                href={article.url}
                target="_blank"
                rel="noreferrer"
                className="text-sm font-medium text-emerald-300 transition hover:text-emerald-200"
              >
                Đọc tiếp
              </Link>
            </div>
          ) : null}
        </div>
      </div>
    </article>
  );
}

function MetaLine({
  article,
  compact = false,
}: {
  article: NewsArticle;
  compact?: boolean;
}) {
  return (
    <div
      className={`flex flex-wrap items-center gap-3 ${
        compact ? "text-[11px]" : "text-xs"
      } text-slate-400`}
    >
      {article.source ? (
        <span className="rounded-full bg-white/[0.06] px-3 py-1 text-slate-200">
          {article.source}
        </span>
      ) : null}

      {article.category ? <span>{article.category}</span> : null}

      {article.published_at ? (
        <span className="inline-flex items-center gap-1.5">
          <CalendarDays className="h-3.5 w-3.5" />
          {formatPublishedAt(article.published_at)}
        </span>
      ) : null}
    </div>
  );
}

function NewsImage({
  src,
  alt,
  className,
  fallbackClassName,
}: {
  src: string | null;
  alt: string;
  className: string;
  fallbackClassName?: string;
}) {
  if (src) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={src} alt={alt} className={className} />;
  }

  return (
    <div
      className={
        fallbackClassName ??
        `${className} flex items-center justify-center bg-[linear-gradient(135deg,rgba(16,185,129,0.14),rgba(59,130,246,0.14))] text-slate-400`
      }
    >
      <Newspaper className="h-8 w-8" />
    </div>
  );
}

function EmptyNewsCard({ text }: { text: string }) {
  return (
    <div className="rounded-[24px] bg-white/[0.05] px-5 py-5 text-sm text-slate-400">
      {text}
    </div>
  );
}

function formatPublishedAt(value: string) {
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