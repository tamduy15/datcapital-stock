"use client";

import { useEffect, useRef, useState } from "react";
import { RecentArticlesPreview } from "@/components/dashboard/recent-articles-preview";
import { getRecentArticles } from "@/lib/api/dashboard-api";
import type { RecentArticlesResponse } from "@/types/dashboard";

const RECENT_ARTICLES_REFRESH_MS = 120000;

const EMPTY_DATA: RecentArticlesResponse = {
  articles: [],
};

export function HomeRecentArticlesSection({
  initialData,
}: {
  initialData?: RecentArticlesResponse;
}) {
  const [data, setData] = useState<RecentArticlesResponse>(initialData ?? EMPTY_DATA);
  const [loading, setLoading] = useState(!initialData);
  const [refreshing, setRefreshing] = useState(false);

  const mountedRef = useRef(true);
  const requestInFlightRef = useRef(false);

  async function loadArticles(options?: { silent?: boolean }) {
    const silent = options?.silent ?? false;

    if (requestInFlightRef.current) return;
    requestInFlightRef.current = true;

    try {
      if (!silent) {
        setLoading(true);
      } else {
        setRefreshing(true);
      }

      const next = await getRecentArticles(6);

      if (!mountedRef.current) return;
      setData(next);
    } catch (error) {
      console.error("Failed to refresh recent articles", error);
    } finally {
      requestInFlightRef.current = false;

      if (!mountedRef.current) return;

      if (!silent) {
        setLoading(false);
      } else {
        setRefreshing(false);
      }
    }
  }

  useEffect(() => {
    mountedRef.current = true;

    if (!initialData) {
      loadArticles();
    }

    const intervalId = window.setInterval(() => {
      if (document.hidden) return;
      loadArticles({ silent: true });
    }, RECENT_ARTICLES_REFRESH_MS);

    return () => {
      mountedRef.current = false;
      window.clearInterval(intervalId);
    };
  }, []);

  return (
    <div className="liquid-glass rounded-[24px] p-4 md:p-5">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h3 className="text-lg font-semibold text-white md:text-xl">
            Tin nổi bật
          </h3>
          <p className="mt-1 text-sm soft-text">
            Điểm tin thị trường và doanh nghiệp. Xem chi tiết tại trang gốc.
          </p>
        </div>

      </div>

      <div className="mt-4">
        {loading && !data.articles.length ? (
          <div className="rounded-[18px] bg-white/[0.04] px-4 py-4 text-sm text-slate-300">
            Đang tải tin tức...
          </div>
        ) : (
          <RecentArticlesPreview articles={data.articles} />
        )}
      </div>
    </div>
  );
}