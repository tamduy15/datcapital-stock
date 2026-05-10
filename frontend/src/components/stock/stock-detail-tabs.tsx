"use client";

import { useState } from "react";
import { formatCompactNumber, formatIndex, formatNullableText, formatPercent, formatPrice } from "@/lib/format/number";
import type { StockDetailResponse } from "@/types/stock-detail";
import { StockAnalysisTab } from "@/components/stock/stock-analysis-tab";

type TabKey = "analysis" | "company" | "news";

export function StockDetailTabs({
  company,
  companyNews,
  companyEvents,
  analysis,
}: {
  company: StockDetailResponse["company"];
  companyNews: StockDetailResponse["company_news"];
  companyEvents: StockDetailResponse["company_events"];
  analysis: {
    market_context_summary?: string;
    execution_note?: string;
    positioning_summary?: string;
    invalid_condition_summary?: string;
    recommendation_label: string;
    recommendation_reason: string;
    trend_summary: string;
    price_action_summary: string;
    support_resistance_summary: string;
    money_flow_summary: string;
    indicator_summary: string;
    final_assessment_summary: string;
    deep_insight_summary: string;
    strengths: string[];
    risks: string[];
    priority_action: string;
    trade_scenarios: Array<{ title: string; description: string }>;
    position: {
      quality_score: number;
      quality_label: string;
      holding: boolean;
      entry_price: number | null;
      pnl_pct: number | null;
      stop_loss: number | null;
      target1: number | null;
      target2: number | null;
      target3: number | null;
      target4: number | null;
      trailing_stop: number | null;
      signal_code: string | null;
    };
  };
}) {
  const [activeTab, setActiveTab] = useState<TabKey>("analysis");

  return (
    <section className="liquid-glass flex h-full min-h-[420px] flex-col rounded-[32px] p-5 md:p-6">
      <div className="flex flex-wrap gap-2">
        <TabButton
          label="Phân tích"
          active={activeTab === "analysis"}
          onClick={() => setActiveTab("analysis")}
        />
        <TabButton
          label="Doanh nghiệp"
          active={activeTab === "company"}
          onClick={() => setActiveTab("company")}
        />
        <TabButton
          label="Tin tức"
          active={activeTab === "news"}
          onClick={() => setActiveTab("news")}
        />
      </div>

      <div className="stock-detail-scroll mt-6 min-h-0 flex-1 overflow-y-auto pr-1">
        {activeTab === "analysis" ? <StockAnalysisTab analysis={analysis} /> : null}
        {activeTab === "company" ? <CompanyTab company={company} /> : null}
        {activeTab === "news" ? (
          <CompanyNewsTab companyNews={companyNews} companyEvents={companyEvents} />
        ) : null}
      </div>
    </section>
  );
}

function InfoRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[18px] bg-white/[0.04] px-4 py-3">
      <div className="text-[11px] uppercase tracking-[0.16em] muted-text">{label}</div>
      <div className="mt-1 text-sm font-medium text-slate-100">{value}</div>
    </div>
  );
}

function MetricTile({
  label,
  value,
  valueClass = "text-white",
}: {
  label: string;
  value: string;
  valueClass?: string;
}) {
  return (
    <div className="rounded-[18px] bg-white/[0.04] px-4 py-3">
      <div className="text-[11px] uppercase tracking-[0.16em] muted-text">{label}</div>
      <div className={`mt-1 text-sm font-semibold ${valueClass}`}>{value}</div>
    </div>
  );
}

function NewsCard({
  title,
  summary,
  publishedAt,
  source,
  url,
}: {
  title: string;
  summary: string | null;
  publishedAt: string | null;
  source: string | null;
  url: string | null;
}) {
  return (
    <div className="rounded-[22px] bg-white/[0.04] p-4">
      <div className="text-sm font-semibold leading-6 text-white">{title}</div>

      <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-400">
        {publishedAt ? <span>{publishedAt}</span> : null}
        {source ? <span>{source}</span> : null}
      </div>

      {summary ? (
        <div className="mt-3 text-sm leading-6 text-slate-400">{summary}</div>
      ) : null}

      {url ? (
        <div className="mt-4">
          <a
            href={url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex rounded-full bg-white/[0.08] px-4 py-2 text-sm font-medium text-slate-100 transition hover:bg-white/[0.12]"
          >
            Xem chi tiết tại {source ?? "nguồn gốc"}
          </a>
        </div>
      ) : null}
    </div>
  );
}

function EmptyText({ text }: { text: string }) {
  return (
    <div className="rounded-[22px] bg-white/[0.04] px-4 py-4 text-sm text-slate-400">
      {text}
    </div>
  );
}

function DataStatusNotice({
  title,
  text,
}: {
  title: string;
  text: string;
}) {
  return (
    <div className="rounded-[22px] border border-amber-400/15 bg-amber-500/8 px-4 py-4">
      <div className="text-sm font-semibold text-amber-200">{title}</div>
      <div className="mt-2 text-sm leading-6 text-amber-100/80">{text}</div>
    </div>
  );
}


function TabButton({
  label,
  active,
  onClick,
}: {
  label: string;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <button
      onClick={onClick}
      className={`rounded-full px-4 py-2 text-sm font-medium transition ${
        active
          ? "bg-white/[0.12] text-white"
          : "bg-white/[0.05] text-slate-300 hover:bg-white/[0.08]"
      }`}
    >
      {label}
    </button>
  );
}

function CompanyTab({
  company,
}: {
  company: StockDetailResponse["company"];
}) {
  const ratios = company.ratios ?? {};

  const hasCompanyMeta =
    !!company.company_name ||
    !!company.industry ||
    !!company.sector ||
    !!company.exchange ||
    company.charter_capital != null ||
    company.issued_share != null;

  const hasDescription = !!company.description;
  const hasHistory = !!company.history;

  return (
    <div className="space-y-5">
      {!hasDescription ? (
        <DataStatusNotice
          title="Nguồn thông tin doanh nghiệp đang được cập nhật"
          text="Một số dữ liệu mô tả, lịch sử doanh nghiệp và hồ sơ tham chiếu hiện chưa đồng bộ ổn định từ nguồn upstream. Các chỉ số giá và tài chính vẫn đang được cập nhật bình thường."
        />
      ) : null}

      <div className="rounded-[26px] bg-white/[0.05] p-5">
        <div className="text-lg font-semibold text-white">Thông tin doanh nghiệp</div>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <InfoRow label="Tên doanh nghiệp" value={formatNullableText(company.company_name)} />
          <InfoRow label="Ngành" value={formatNullableText(company.industry)} />
          <InfoRow label="Sector" value={formatNullableText(company.sector)} />
          <InfoRow label="Sàn" value={formatNullableText(company.exchange)} />
          <InfoRow
            label="Vốn điều lệ"
            value={company.charter_capital != null ? formatCompactNumber(company.charter_capital) : "--"}
          />
          <InfoRow
            label="CP lưu hành"
            value={company.issued_share != null ? formatCompactNumber(company.issued_share) : "--"}
          />
        </div>

        <div className="mt-5 rounded-[22px] bg-white/[0.04] p-4">
          <div className="text-sm font-medium text-slate-200">Mô tả doanh nghiệp</div>
          <div className="mt-2 text-sm leading-7 text-slate-400">
            {company.description ??
              "Thông tin mô tả doanh nghiệp đang được cập nhật lại từ nguồn dữ liệu tham chiếu."}
          </div>
        </div>

        {hasHistory ? (
          <div className="mt-4 rounded-[22px] bg-white/[0.04] p-4">
            <div className="text-sm font-medium text-slate-200">Lịch sử doanh nghiệp</div>
            <div className="mt-2 text-sm leading-7 text-slate-400">{company.history}</div>
          </div>
        ) : null}
      </div>

      <div className="rounded-[26px] bg-white/[0.05] p-5">
        <div className="text-lg font-semibold text-white">Chỉ số tài chính</div>
        <div className="mt-2 text-sm text-slate-400">
          Kỳ dữ liệu: {formatNullableText(ratios.period)}
        </div>

        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
          <MetricTile label="P/E" value={ratios.pe != null ? formatPrice(ratios.pe) : "--"} />
          <MetricTile label="P/B" value={ratios.pb != null ? formatPrice(ratios.pb) : "--"} />
          <MetricTile label="ROE" value={ratios.roe != null ? formatPrice(ratios.roe) : "--"} />
          <MetricTile label="EPS" value={ratios.eps != null ? formatCompactNumber(ratios.eps) : "--"} />
          <MetricTile label="BVPS" value={ratios.bvps != null ? formatCompactNumber(ratios.bvps) : "--"} />
          <MetricTile label="Beta" value={ratios.beta != null ? formatPrice(ratios.beta) : "--"} />
          <MetricTile label="P/S" value={ratios.ps != null ? formatPrice(ratios.ps) : "--"} />
          <MetricTile label="EV/EBIT" value={ratios.ev_ebit != null ? formatPrice(ratios.ev_ebit) : "--"} />
          <MetricTile label="EV/EBITDA" value={ratios.ev_ebitda != null ? formatPrice(ratios.ev_ebitda) : "--"} />
          <MetricTile label="Market Cap" value={ratios.market_cap != null ? formatCompactNumber(ratios.market_cap) : "--"} />
          <MetricTile label="52W High" value={ratios.high_52w != null ? formatIndex(ratios.high_52w) : "--"} />
          <MetricTile label="52W Low" value={ratios.low_52w != null ? formatIndex(ratios.low_52w) : "--"} />
          <MetricTile label="1M" value={ratios.change_1m != null ? formatPercent(ratios.change_1m) : "--"} />
          <MetricTile label="1Y" value={ratios.change_1y != null ? formatPercent(ratios.change_1y) : "--"} />
          <MetricTile
            label="Sở hữu NN"
            value={ratios.foreign_ownership_pct != null ? formatPercent(ratios.foreign_ownership_pct) : "--"}
          />
        </div>
      </div>

      {!hasCompanyMeta ? (
        <EmptyText text="Hiện chưa có thêm dữ liệu hồ sơ doanh nghiệp ngoài phần metadata cơ bản." />
      ) : null}
    </div>
  );
}

function CompanyNewsTab({
  companyNews,
  companyEvents,
}: {
  companyNews: StockDetailResponse["company_news"];
  companyEvents: StockDetailResponse["company_events"];
}) {
  const hasNews = companyNews.length > 0;
  const hasEvents = companyEvents.length > 0;
  const isEmpty = !hasNews && !hasEvents;

  return (
    <div className="space-y-5">
      {isEmpty ? (
        <DataStatusNotice
          title="Nguồn tin doanh nghiệp đang được cập nhật"
          text="Tin tức và sự kiện doanh nghiệp hiện chưa đồng bộ ổn định từ nguồn tham chiếu. Khi nguồn dữ liệu khôi phục, nội dung sẽ tự động hiển thị lại tại đây."
        />
      ) : null}

      <div className="rounded-[26px] bg-white/[0.05] p-5">
        <div className="text-lg font-semibold text-white">Tin tức doanh nghiệp</div>

        <div className="mt-4 space-y-3">
          {hasNews ? (
            companyNews.map((item, index) => (
              <NewsCard
                key={`${item.url ?? "news"}-${index}`}
                title={item.title ?? "Tin tức doanh nghiệp"}
                summary={item.summary}
                publishedAt={item.published_at}
                source={item.source}
                url={item.url}
              />
            ))
          ) : (
            <EmptyText text="Chưa có tin tức doanh nghiệp từ nguồn dữ liệu hiện tại." />
          )}
        </div>
      </div>

      <div className="rounded-[26px] bg-white/[0.05] p-5">
        <div className="text-lg font-semibold text-white">Sự kiện doanh nghiệp</div>

        <div className="mt-4 space-y-3">
          {hasEvents ? (
            companyEvents.map((item, index) => (
              <NewsCard
                key={`${item.title ?? "event"}-${index}`}
                title={item.title ?? "Sự kiện doanh nghiệp"}
                summary={item.summary}
                publishedAt={item.published_at}
                source={item.source}
                url={item.url}
              />
            ))
          ) : (
            <EmptyText text="Chưa có sự kiện doanh nghiệp từ nguồn dữ liệu hiện tại." />
          )}
        </div>
      </div>
    </div>
  );
}
