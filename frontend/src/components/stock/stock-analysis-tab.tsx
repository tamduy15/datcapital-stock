type Props = {
  analysis: {
    recommendation_label: string;
    recommendation_reason: string;
    trend_summary: string;
    price_action_summary: string;
    support_resistance_summary: string;
    money_flow_summary: string;
    indicator_summary: string;
    final_assessment_summary: string;
    deep_insight_summary: string;
    market_context_summary?: string;
    execution_note?: string;
    positioning_summary?: string;
    invalid_condition_summary?: string;
    priority_action: string;
    strengths: string[];
    risks: string[];
    trade_scenarios: Array<{ title: string; description: string }>;
    position: {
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
      quality_score?: number;
      quality_label?: string;
    };
  };
};

export function StockAnalysisTab({ analysis }: Props) {
  const recommendationText = analysis.recommendation_label.toLowerCase();
  const positive =
    recommendationText.includes("mua") ||
    recommendationText.includes("nắm giữ");

  const pnlText =
    analysis.position.pnl_pct != null
      ? `${analysis.position.pnl_pct > 0 ? "+" : ""}${analysis.position.pnl_pct.toFixed(2)}%`
      : "--";

  const pnlClass =
    analysis.position.pnl_pct == null
      ? "text-white"
      : analysis.position.pnl_pct >= 0
        ? "text-emerald-400"
        : "text-rose-400";

  const recommendationClass = positive ? "text-emerald-400" : "text-amber-300";

  return (
    <div className="space-y-5">
      <section className="rounded-[24px] border border-white/10 bg-white/[0.04] p-4">
        <div className="text-[11px] uppercase tracking-[0.14em] text-slate-400">
          Khuyến nghị trung tâm
        </div>
        <div className={`mt-2 text-lg font-semibold ${recommendationClass}`}>
          {analysis.recommendation_label}
        </div>
        <p className="mt-2 text-sm leading-6 text-slate-200">
          {analysis.recommendation_reason}
        </p>

        {analysis.priority_action ? (
          <div className="mt-4 rounded-2xl bg-white/[0.04] p-3">
            <div className="text-[11px] uppercase tracking-[0.14em] text-slate-400">
              Ưu tiên hành động
            </div>
            <div className="mt-2 text-sm leading-6 text-slate-100">
              {analysis.priority_action}
            </div>
          </div>
        ) : null}
      </section>

      <section className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        <MiniCard label="Signal" value={analysis.position.signal_code ?? "--"} />
        <MiniCard label="P/L" value={pnlText} valueClass={pnlClass} />
        <MiniCard label="Hệ thống" value={analysis.position.quality_label ?? "--"} />
        <MiniCard label="Stoploss" value={fmt(analysis.position.stop_loss)} />
        <MiniCard label="Trailing stop" value={fmt(analysis.position.trailing_stop)} />
      </section>

      {(analysis.market_context_summary || analysis.positioning_summary) ? (
        <section className="grid grid-cols-1 gap-4">
          {analysis.market_context_summary ? (
            <NarrativeCard title="Bối cảnh Hệ thống" text={analysis.market_context_summary} />
          ) : null}
          {analysis.positioning_summary ? (
            <NarrativeCard title="Vị thế của Hệ thống" text={analysis.positioning_summary} />
          ) : null}
        </section>
      ) : null}

      <NarrativeCard title="Xu hướng" text={analysis.trend_summary} />
      <NarrativeCard title="Hành động giá" text={analysis.price_action_summary} />
      <NarrativeCard title="Hỗ trợ / Kháng cự / Quản trị" text={analysis.support_resistance_summary} />
      <NarrativeCard title="Dòng tiền" text={analysis.money_flow_summary} />
      <NarrativeCard title="Tín hiệu kỹ thuật" text={analysis.indicator_summary} />
      <NarrativeCard title="Insight cốt lõi" text={analysis.deep_insight_summary} />

      {analysis.execution_note ? (
        <NarrativeCard title="Gợi ý thực thi" text={analysis.execution_note} />
      ) : null}

      <section className="grid grid-cols-1 gap-4">
        <div className="rounded-[24px] border border-emerald-400/20 bg-emerald-500/10 p-4">
          <div className="text-sm font-semibold text-emerald-300">Điểm mạnh của Hệ thống</div>
          <div className="mt-3 space-y-3">
            {analysis.strengths?.length ? (
              analysis.strengths.map((item, index) => (
                <div key={`${item}-${index}`} className="rounded-2xl bg-white/[0.04] p-3 text-sm leading-6 text-slate-200">
                  {item}
                </div>
              ))
            ) : (
              <EmptyText text="Chưa có điểm mạnh nổi bật." />
            )}
          </div>
        </div>

        <div className="rounded-[24px] border border-rose-400/20 bg-rose-500/10 p-4">
          <div className="text-sm font-semibold text-rose-300">Rủi ro cần lưu ý</div>
          <div className="mt-3 space-y-3">
            {analysis.risks?.length ? (
              analysis.risks.map((item, index) => (
                <div key={`${item}-${index}`} className="rounded-2xl bg-white/[0.04] p-3 text-sm leading-6 text-slate-200">
                  {item}
                </div>
              ))
            ) : (
              <EmptyText text="Chưa có rủi ro nổi bật." />
            )}
          </div>
        </div>
      </section>

      {analysis.invalid_condition_summary ? (
        <NarrativeCard
          title="Điều kiện làm mất hiệu lực luận điểm"
          text={analysis.invalid_condition_summary}
        />
      ) : null}

      <NarrativeCard
        title="Kết luận cuối cùng"
        text={analysis.final_assessment_summary}
      />

      <section className="rounded-[24px] border border-white/10 bg-white/[0.04] p-4">
        <div className="text-sm font-semibold text-white">Kịch bản giao dịch</div>
        <div className="mt-3 space-y-3">
          {analysis.trade_scenarios?.length ? (
            analysis.trade_scenarios.map((scenario) => (
              <div key={scenario.title} className="rounded-2xl bg-white/[0.04] p-3">
                <div className="text-sm font-medium text-slate-100">{scenario.title}</div>
                <div className="mt-1 text-sm leading-6 text-slate-300">{scenario.description}</div>
              </div>
            ))
          ) : (
            <EmptyText text="Chưa có kịch bản giao dịch." />
          )}
        </div>
      </section>
    </div>
  );
}

function MiniCard({
  label,
  value,
  valueClass = "text-white",
}: {
  label: string;
  value: string;
  valueClass?: string;
}) {
  return (
    <div className="rounded-[20px] border border-white/10 bg-white/[0.04] p-3">
      <div className="text-[11px] uppercase tracking-[0.14em] text-slate-400">{label}</div>
      <div className={`mt-1 text-sm font-semibold ${valueClass}`}>{value}</div>
    </div>
  );
}

function NarrativeCard({ title, text }: { title: string; text: string }) {
  if (!text) return null;
  return (
    <section className="rounded-[24px] border border-white/10 bg-white/[0.04] p-4">
      <div className="text-sm font-semibold text-white">{title}</div>
      <p className="mt-2 text-sm leading-6 text-slate-300">{text}</p>
    </section>
  );
}

function EmptyText({ text }: { text: string }) {
  return (
    <div className="rounded-2xl bg-white/[0.04] p-3 text-sm text-slate-400">
      {text}
    </div>
  );
}

function fmt(value: number | null) {
  return value != null ? value.toFixed(2) : "--";
}