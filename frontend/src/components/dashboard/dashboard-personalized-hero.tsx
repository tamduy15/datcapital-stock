"use client";

import { useEffect, useMemo, useState } from "react";
import { getMe, type AuthUser } from "@/lib/api/auth-api";
import {
  getDashboardWatchlist,
  getMarketInsight,
} from "@/lib/api/dashboard-api";
import type {
  DashboardWatchlistResponse,
  MarketInsightResponse,
} from "@/types/dashboard";
import { handleExpiredSession, isAuthExpiredMessage } from "@/lib/auth-session";

type SessionContext = {
  hour: number;
  isWeekend: boolean;
  isTradingSession: boolean;
  timeBucket: "morning" | "noon" | "afternoon" | "evening";
};

function getVietnamSessionContext(): SessionContext {
  const now = new Date();

  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Ho_Chi_Minh",
    weekday: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(now);

  const map = Object.fromEntries(parts.map((p) => [p.type, p.value]));
  const weekday = String(map.weekday ?? "");
  const hour = Number(map.hour ?? "0");
  const minute = Number(map.minute ?? "0");

  const isWeekend = weekday === "Sat" || weekday === "Sun";
  const currentMinutes = hour * 60 + minute;

  const inMorningSession =
    currentMinutes >= 9 * 60 && currentMinutes <= 11 * 60 + 30;
  const inAfternoonSession =
    currentMinutes >= 13 * 60 && currentMinutes <= 15 * 60;

  const isTradingSession =
    !isWeekend && (inMorningSession || inAfternoonSession);

  const timeBucket: SessionContext["timeBucket"] =
    hour < 11 ? "morning" : hour < 13 ? "noon" : hour < 18 ? "afternoon" : "evening";

  return {
    hour,
    isWeekend,
    isTradingSession,
    timeBucket,
  };
}

function getSalutation(name: string) {
  return `Chào ${name},`;
}

function getWatchlistBias(summary?: DashboardWatchlistResponse["summary"] | null) {
  const buy = summary?.buy ?? 0;
  const sell = summary?.sell ?? 0;
  const hold = summary?.hold ?? 0;
  const total = summary?.total ?? 0;

  if (total === 0) return "empty";
  if (buy >= sell + 2) return "buy_dominant";
  if (sell >= buy + 2) return "sell_dominant";
  if (hold > 0 && buy === sell) return "balanced_hold";
  return "balanced";
}

function buildPrimaryMessage(
  name: string,
  ctx: SessionContext,
  watchlist: DashboardWatchlistResponse | null,
  insight: MarketInsightResponse | null
) {
  const summary = watchlist?.summary;
  const total = summary?.total ?? 0;
  const buy = summary?.buy ?? 0;
  const hold = summary?.hold ?? 0;
  const sell = summary?.sell ?? 0;

  const marketLabel = insight?.market_view?.label ?? "";
  const bias = getWatchlistBias(summary);

  if (ctx.isWeekend) {
    if (marketLabel === "Tích cực") {
      return `Chúc ${name} cuối tuần nhiều cảm hứng. Bức tranh thị trường đang nghiêng về hướng tích cực, rất phù hợp để chuẩn bị danh sách mã cho tuần giao dịch mới.`;
    }
    if (marketLabel === "Thận trọng") {
      return `Chúc ${name} cuối tuần thư thái. Thị trường đang ở trạng thái thận trọng, đây là lúc tốt để rà soát lại rủi ro và chuẩn bị kịch bản phòng thủ cho tuần tới.`;
    }
    if (total === 0) {
      return `Chúc ${name} cuối tuần hiệu quả. Đây là thời điểm phù hợp để xây dựng watchlist và lên kế hoạch giao dịch cho tuần mới.`;
    }
    return `Chúc ${name} cuối tuần nhiều năng lượng. Đây là lúc phù hợp để nhìn lại watchlist, chọn lại các mã trọng tâm và chuẩn bị cho tuần giao dịch tiếp theo.`;
  }

  if (ctx.isTradingSession) {
    if (marketLabel === "Tích cực" && bias === "buy_dominant") {
      return `Chúc ${name} có một phiên giao dịch hiệu quả. Thị trường đang ở trạng thái tích cực và watchlist của bạn cũng đang nghiêng mạnh về BUY, hãy tận dụng cơ hội nhưng vẫn giữ kỷ luật giải ngân.`;
    }

    if (marketLabel === "Thận trọng" && bias === "sell_dominant") {
      return `Chúc ${name} giao dịch thật tỉnh táo. Thị trường đang thận trọng và watchlist cũng nghiêng về SELL, nên ưu tiên quản trị rủi ro và xử lý vị thế dứt khoát.`;
    }

    if (marketLabel === "Tích cực") {
      return `Chúc ${name} có một phiên giao dịch hiệu quả. Bối cảnh thị trường đang tích cực, phù hợp để bám sát các tín hiệu mạnh và chọn điểm vào thật rõ ràng.`;
    }

    if (marketLabel === "Thận trọng") {
      return `Chúc ${name} có một phiên giao dịch tỉnh táo và kỷ luật. Bối cảnh thị trường đang thận trọng, hãy ưu tiên quản trị rủi ro và chỉ hành động khi tín hiệu đủ rõ.`;
    }

    if (marketLabel === "Trung tính" && bias === "buy_dominant") {
      return `Chúc ${name} có một phiên giao dịch hiệu quả. Thị trường đang khá cân bằng, nhưng watchlist của bạn đang nghiêng về BUY, vì vậy nên ưu tiên những mã có cấu trúc đẹp và tín hiệu xác nhận tốt.`;
    }

    if (marketLabel === "Trung tính" && bias === "sell_dominant") {
      return `Chúc ${name} có một phiên giao dịch hiệu quả. Thị trường chưa nghiêng rõ về một phía, trong khi watchlist đang có nhiều mã SELL, vì vậy hãy ưu tiên giữ sự chủ động và quản trị danh mục thật chặt.`;
    }

    if (bias === "buy_dominant") {
      return `Chúc ${name} có một phiên giao dịch hiệu quả. Watchlist hiện nghiêng về BUY, phù hợp để tập trung vào các cơ hội đang cho tín hiệu rõ nhất.`;
    }

    if (bias === "sell_dominant") {
      return `Chúc ${name} giao dịch tỉnh táo và hiệu quả. Watchlist hiện nghiêng về SELL, vì vậy hãy ưu tiên kiểm soát rủi ro và hạn chế các quyết định vội vàng.`;
    }

    if (total === 0) {
      return `Chúc ${name} có một phiên giao dịch hiệu quả. Dashboard đã sẵn sàng, giờ là lúc chọn những mã đáng chú ý để bắt đầu xây dựng watchlist của mình.`;
    }

    return `Chúc ${name} có một phiên giao dịch hiệu quả. Hãy bám sát tín hiệu, ưu tiên điểm vào rõ ràng và hành động đúng với kế hoạch đã đặt ra.`;
  }

  if (ctx.timeBucket === "morning") {
    if (marketLabel === "Tích cực") {
      return `Chúc ${name} buổi sáng nhiều năng lượng. Bức tranh thị trường đang tích cực, rất phù hợp để chuẩn bị kịch bản cho một phiên giao dịch chủ động.`;
    }
    if (marketLabel === "Thận trọng") {
      return `Chúc ${name} buổi sáng thật sáng suốt. Thị trường đang nghiêng về trạng thái thận trọng, nên hôm nay càng cần chuẩn bị kế hoạch giao dịch thật kỹ.`;
    }
    return total > 0
      ? `Chúc ${name} buổi sáng nhiều năng lượng. Hãy tranh thủ rà soát watchlist và chuẩn bị kịch bản cho phiên giao dịch hôm nay.`
      : `Chúc ${name} buổi sáng nhiều năng lượng. Đây là thời điểm phù hợp để chọn mã theo dõi và chuẩn bị kế hoạch giao dịch cho hôm nay.`;
  }

  if (ctx.timeBucket === "noon") {
    if (marketLabel === "Tích cực" && bias === "buy_dominant") {
      return `Chúc ${name} buổi trưa thư thái. Thị trường và watchlist đều đang nghiêng về hướng tích cực, đây là lúc tốt để chuẩn bị cho phần còn lại của phiên.`;
    }
    if (marketLabel === "Thận trọng" && bias === "sell_dominant") {
      return `Chúc ${name} buổi trưa thật bình tĩnh. Cả thị trường và watchlist đều đang thiên về trạng thái thận trọng, nên hãy ưu tiên sự rõ ràng trong từng quyết định.`;
    }
    return total > 0
      ? `Chúc ${name} buổi trưa thư thái. Đây là lúc phù hợp để nhìn nhanh watchlist và chuẩn bị cho phần còn lại của phiên.`
      : `Chúc ${name} buổi trưa thư thái. Dashboard đang sẵn sàng để bạn chọn mã theo dõi cho phần còn lại của ngày giao dịch.`;
  }

  if (ctx.timeBucket === "afternoon") {
    if (marketLabel === "Tích cực") {
      return `Chúc ${name} buổi chiều hiệu quả. Thị trường đang giữ nhịp tích cực, phù hợp để tập trung vào những mã có tín hiệu rõ và dòng tiền tốt.`;
    }
    if (marketLabel === "Thận trọng") {
      return `Chúc ${name} buổi chiều thật tỉnh táo. Thị trường đang thận trọng, hãy ưu tiên sự chắc chắn và quản trị vị thế thật chặt.`;
    }
    return total > 0
      ? `Chúc ${name} buổi chiều hiệu quả. Hãy theo dõi sát các mã trong watchlist và ưu tiên những tín hiệu rõ ràng nhất.`
      : `Chúc ${name} buổi chiều hiệu quả. Đây là lúc phù hợp để quan sát thị trường và chọn ra những mã đáng chú ý cho danh mục theo dõi.`;
  }

  if (marketLabel === "Tích cực") {
    return `Chúc ${name} buổi tối thư thái. Thị trường đang để lại một sắc thái tích cực, rất phù hợp để tổng kết watchlist và chuẩn bị cho phiên giao dịch tiếp theo.`;
  }

  if (marketLabel === "Thận trọng") {
    return `Chúc ${name} buổi tối thư thái. Thị trường đang ở trạng thái thận trọng, đây là lúc tốt để nhìn lại danh mục và chuẩn bị kế hoạch phòng thủ cho phiên tới.`;
  }

  return total > 0
    ? `Chúc ${name} buổi tối thư thái. Đây là thời điểm tốt để tổng kết watchlist, rà soát tín hiệu và chuẩn bị cho phiên giao dịch tiếp theo.`
    : `Chúc ${name} buổi tối thư thái. Hãy dùng dashboard để chuẩn bị watchlist và kế hoạch giao dịch cho ngày mai.`;
}

function buildSecondaryMessage(
  ctx: SessionContext,
  watchlist: DashboardWatchlistResponse | null,
  insight: MarketInsightResponse | null
) {
  const summary = watchlist?.summary;
  const total = summary?.total ?? 0;
  const buy = summary?.buy ?? 0;
  const hold = summary?.hold ?? 0;
  const sell = summary?.sell ?? 0;

  const marketLabel = insight?.market_view?.label ?? "Trung tính";
  const marketSummary = insight?.market_view?.summary ?? "";
  const bias = getWatchlistBias(summary);

  if (total === 0) {
    return marketSummary
      ? `Thị trường hiện được đánh giá ${marketLabel.toLowerCase()}. ${marketSummary}`
      : "Hiện watchlist của bạn chưa có mã nào. Bạn có thể bắt đầu từ Screener hoặc tìm kiếm nhanh để thêm các mã đáng chú ý.";
  }

  if (ctx.isTradingSession) {
    if (bias === "buy_dominant") {
      return `Thị trường hiện ở trạng thái ${marketLabel.toLowerCase()}. Watchlist có ${total} mã: ${buy} BUY, ${hold} HOLD, ${sell} SELL — thiên về cơ hội mở rộng vị thế nhưng vẫn cần giữ kỷ luật giải ngân.`;
    }

    if (bias === "sell_dominant") {
      return `Thị trường hiện ở trạng thái ${marketLabel.toLowerCase()}. Watchlist có ${total} mã: ${buy} BUY, ${hold} HOLD, ${sell} SELL — nghiêng về phòng thủ và ưu tiên quản trị rủi ro danh mục.`;
    }

    return `Thị trường hiện ở trạng thái ${marketLabel.toLowerCase()}. Watchlist có ${total} mã: ${buy} BUY, ${hold} HOLD, ${sell} SELL — phù hợp để theo dõi tín hiệu mới và hành động đúng với kế hoạch.`;
  }

  if (ctx.isWeekend) {
    return `Thị trường gần nhất được đánh giá ${marketLabel.toLowerCase()}. Watchlist hiện có ${total} mã: ${buy} BUY, ${hold} HOLD, ${sell} SELL — đây là lúc phù hợp để rà soát lại danh mục cho tuần mới.`;
  }

  return `Thị trường hiện ở trạng thái ${marketLabel.toLowerCase()}. Watchlist có ${total} mã: ${buy} BUY, ${hold} HOLD, ${sell} SELL — dashboard sẽ giúp bạn theo dõi tín hiệu, nhận định thị trường và các mã cần ưu tiên.`;
}

function getHeroToneClass(insight: MarketInsightResponse | null) {
  const label = insight?.market_view?.label;

  if (label === "Tích cực") {
    return "text-emerald-300";
  }
  if (label === "Thận trọng") {
    return "text-amber-300";
  }
  return "text-cyan-300";
}

export function DashboardPersonalizedHero() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [watchlist, setWatchlist] = useState<DashboardWatchlistResponse | null>(null);
  const [insight, setInsight] = useState<MarketInsightResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;

    async function loadData() {
      try {
        const [me, watchlistData, marketInsight] = await Promise.all([
          getMe(),
          getDashboardWatchlist(),
          getMarketInsight(),
        ]);

        if (!cancelled) {
          setUser(me);
          setWatchlist(watchlistData);
          setInsight(marketInsight);
        }
      } catch (err) {
        const message =
          err instanceof Error ? err.message : "Không tải được dashboard cá nhân hóa";

        if (isAuthExpiredMessage(message) || message === "AUTH_REQUIRED") {
          handleExpiredSession("/dashboard", message);
          return;
        }

        if (!cancelled) {
          setUser(null);
          setWatchlist(null);
          setInsight(null);
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    loadData();

    return () => {
      cancelled = true;
    };
  }, []);

  const displayName = useMemo(() => {
    if (user?.full_name?.trim()) return user.full_name.trim();
    if (user?.username?.trim()) return user.username.trim();
    return "bạn";
  }, [user]);

  const ctx = useMemo(() => getVietnamSessionContext(), []);
  const salutation = useMemo(() => getSalutation(displayName), [displayName]);
  const primaryMessage = useMemo(
    () => buildPrimaryMessage(displayName, ctx, watchlist, insight),
    [displayName, ctx, watchlist, insight]
  );
  const secondaryMessage = useMemo(
    () => buildSecondaryMessage(ctx, watchlist, insight),
    [ctx, watchlist, insight]
  );
  const toneClass = useMemo(() => getHeroToneClass(insight), [insight]);

  return (
    <section className="liquid-glass rounded-[30px] p-6 md:p-8">
      <div className="flex flex-wrap items-center gap-3">
        <div className="text-[11px] font-medium uppercase tracking-[0.22em] muted-text">
          Dashboard cá nhân
        </div>

        {!loading && insight?.market_view?.label ? (
          <span className={`rounded-full bg-white/[0.06] px-3 py-1 text-sm font-medium ${toneClass}`}>
            {insight.market_view.label}
          </span>
        ) : null}
      </div>

      <h1 className="mt-3 text-3xl font-semibold leading-tight text-white md:text-5xl">
        {loading ? "Chào bạn," : salutation}
      </h1>

      <p className="mt-4 max-w-4xl text-base leading-7 soft-text">
        {loading
          ? "Đang chuẩn bị lời chào và bức tranh tổng quan cho dashboard của bạn..."
          : primaryMessage}
      </p>

      <p className="mt-3 max-w-4xl text-sm leading-7 text-slate-400">
        {loading
          ? "Dashboard sẽ hiển thị trạng thái watchlist và nhịp thị trường phù hợp với thời điểm hiện tại."
          : secondaryMessage}
      </p>
    </section>
  );
}