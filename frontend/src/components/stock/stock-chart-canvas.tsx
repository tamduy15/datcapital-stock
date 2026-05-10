"use client";

import { useEffect, useMemo, useRef } from "react";
import {
  CandlestickSeries,
  createChart,
  createSeriesMarkers,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  type IChartApi,
  type ISeriesApi,
  type MouseEventParams,
  type Time,
} from "lightweight-charts";
import type { StockChartResponse } from "@/types/stock-chart";

type Props = {
  data: StockChartResponse;
};

type OverlayMarker = {
  x: number;
  y: number;
  side: "BUY" | "SELL";
  color: string;
  digit: string;
  price: number | null;
  key: string;
};

export function StockChartCanvas({ data }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const overlayRef = useRef<HTMLDivElement | null>(null);
  const cloudCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const infoBoxRef = useRef<HTMLDivElement | null>(null);

  const chartData = useMemo(() => {
    return data.bars.map((bar) => {
      const fallbackUp = bar.close >= bar.open;
      const color = bar.candle_color ?? (fallbackUp ? "#22c55e" : "#dc2626");

      return {
        time: bar.time as Time,
        open: bar.open,
        high: bar.high,
        low: bar.low,
        close: bar.close,
        color,
        borderColor: color,
        wickColor: color,
      };
    });
  }, [data.bars]);

  const volumeData = useMemo(() => {
    return data.bars
      .filter((bar) => bar.volume != null)
      .map((bar) => ({
        time: bar.time as Time,
        value: Number(bar.volume ?? 0),
        color: bar.close >= bar.open ? "rgba(34,197,94,0.45)" : "rgba(239,68,68,0.45)",
      }));
  }, [data.bars]);

  const barMap = useMemo(() => {
    const map = new Map<string, (typeof data.bars)[number]>();
    for (const bar of data.bars) {
      map.set(bar.time, bar);
    }
    return map;
  }, [data.bars]);

  useEffect(() => {
    if (!containerRef.current || !overlayRef.current || !cloudCanvasRef.current || !infoBoxRef.current) {
      return;
    }
    if (!chartData.length) return;

    const container = containerRef.current;
    const overlay = overlayRef.current;
    const cloudCanvas = cloudCanvasRef.current;
    const infoBox = infoBoxRef.current;

    const chart: IChartApi = createChart(container, {
      width: container.clientWidth,
      height: container.clientHeight,
      layout: {
        background: { color: "transparent" },
        textColor: "#cbd5e1",
      },
      grid: {
        vertLines: { color: "rgba(255,255,255,0.05)" },
        horzLines: { color: "rgba(255,255,255,0.05)" },
      },
      rightPriceScale: {
        borderColor: "rgba(255,255,255,0.08)",
      },
      timeScale: {
        borderColor: "rgba(255,255,255,0.08)",
        timeVisible: true,
        rightOffset: 6,
        barSpacing: 8,
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: "rgba(255,255,255,0.12)" },
        horzLine: { color: "rgba(255,255,255,0.12)" },
      },
    });

    const candleSeries: ISeriesApi<"Candlestick"> = chart.addSeries(CandlestickSeries, {
      upColor: "#22c55e",
      downColor: "#dc2626",
      wickUpColor: "#22c55e",
      wickDownColor: "#dc2626",
      borderVisible: false,
      priceScaleId: "right",
    });

    candleSeries.priceScale().applyOptions({
      scaleMargins: {
        top: 0.07,
        bottom: 0.16,
      },
    });
    
    candleSeries.setData(chartData);

    const volumeSeries = chart.addSeries(HistogramSeries, {
      priceScaleId: "",
      base: 0,
      priceFormat: { type: "volume" },
    });

    volumeSeries.priceScale().applyOptions({
      scaleMargins: {
        top: 0.86,
        bottom: 0,
      },
    });

    volumeSeries.setData(volumeData);

    const ma10 = chart.addSeries(LineSeries, { color: "#f472b6", lineWidth: 1 });
    ma10.setData(data.ma_lines.ma10.map((p) => ({ time: p.time as Time, value: p.value })));

    const ma20 = chart.addSeries(LineSeries, { color: "#ef4444", lineWidth: 1 });
    ma20.setData(data.ma_lines.ma20.map((p) => ({ time: p.time as Time, value: p.value })));

    const ma50 = chart.addSeries(LineSeries, { color: "#60a5fa", lineWidth: 1 });
    ma50.setData(data.ma_lines.ma50.map((p) => ({ time: p.time as Time, value: p.value })));

    const ma150 = chart.addSeries(LineSeries, { color: "#a78bfa", lineWidth: 1 });
    ma150.setData(data.ma_lines.ma150.map((p) => ({ time: p.time as Time, value: p.value })));

    const ma200 = chart.addSeries(LineSeries, { color: "#facc15", lineWidth: 1 });
    ma200.setData(data.ma_lines.ma200.map((p) => ({ time: p.time as Time, value: p.value })));

    const trailingStop = chart.addSeries(LineSeries, {
      color: "#f97316",
      lineWidth: 1,
      lineStyle: 2,
    });
    trailingStop.setData(
      data.trailing_stop.map((p) => ({ time: p.time as Time, value: p.value }))
    );

    createSeriesMarkers(
      candleSeries,
      data.markers.map((m) => ({
        time: m.time as Time,
        position: m.side === "BUY" ? "belowBar" : "aboveBar",
        color: m.color,
        shape: m.side === "BUY" ? "arrowUp" : "arrowDown",
        text: "",
      }))
    );

    const renderCloud = () => {
      const canvas = cloudCanvas;
      const dpr = window.devicePixelRatio || 1;
      const width = container.clientWidth;
      const height = container.clientHeight;

      canvas.width = Math.max(1, Math.floor(width * dpr));
      canvas.height = Math.max(1, Math.floor(height * dpr));
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;

      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.scale(dpr, dpr);

      const points = data.base_zone
        .map((point) => {
          const x = chart.timeScale().timeToCoordinate(point.time as Time);
          const yHigh = candleSeries.priceToCoordinate(point.high);
          const yLow = candleSeries.priceToCoordinate(point.low);

          if (x == null || yHigh == null || yLow == null) return null;

          return {
            x,
            yHigh,
            yLow,
            isTight: point.is_tight,
          };
        })
        .filter(Boolean) as Array<{
        x: number;
        yHigh: number;
        yLow: number;
        isTight: boolean;
      }>;

      if (points.length < 2) return;

      let start = 0;

      for (let i = 1; i <= points.length; i++) {
        const isBreak =
          i === points.length || points[i].isTight !== points[start].isTight;

        if (!isBreak) continue;

        const segment = points.slice(start, i);
        if (segment.length >= 2) {
          const isTight = segment[0].isTight;

          ctx.beginPath();
          ctx.moveTo(segment[0].x, segment[0].yHigh);

          for (let j = 1; j < segment.length; j++) {
            ctx.lineTo(segment[j].x, segment[j].yHigh);
          }

          for (let j = segment.length - 1; j >= 0; j--) {
            ctx.lineTo(segment[j].x, segment[j].yLow);
          }

          ctx.closePath();

          ctx.fillStyle = isTight
            ? "rgba(34,197,94,0.16)"
            : "rgba(156,163,175,0.16)";
          ctx.fill();

          ctx.beginPath();
          ctx.moveTo(segment[0].x, segment[0].yHigh);
          for (let j = 1; j < segment.length; j++) {
            ctx.lineTo(segment[j].x, segment[j].yHigh);
          }
          ctx.strokeStyle = isTight
            ? "rgba(34,197,94,0.30)"
            : "rgba(156,163,175,0.30)";
          ctx.lineWidth = 1;
          ctx.stroke();

          ctx.beginPath();
          ctx.moveTo(segment[0].x, segment[0].yLow);
          for (let j = 1; j < segment.length; j++) {
            ctx.lineTo(segment[j].x, segment[j].yLow);
          }
          ctx.strokeStyle = isTight
            ? "rgba(34,197,94,0.30)"
            : "rgba(156,163,175,0.30)";
          ctx.lineWidth = 1;
          ctx.stroke();
        }

        start = i;
      }
    };

    const renderOverlayMarkers = () => {
      overlay.innerHTML = "";

      const points: OverlayMarker[] = [];

      for (const marker of data.markers) {
        if (marker.anchor_price == null) continue;

        const x = chart.timeScale().timeToCoordinate(marker.time as Time);
        const y = candleSeries.priceToCoordinate(marker.anchor_price);

        if (x == null || y == null) continue;

        points.push({
          x,
          y,
          side: marker.side,
          color: marker.color,
          digit: marker.digit,
          price: marker.price,
          key: `${marker.time}-${marker.signal_code}-${marker.digit}-${marker.side}-${marker.price ?? ""}`,
        });
      }

      const grouped = new Map<string, OverlayMarker[]>();
      for (const point of points) {
        const key = `${Math.round(point.x)}-${point.side}`;
        const existing = grouped.get(key) ?? [];
        existing.push(point);
        grouped.set(key, existing);
      }

      for (const [, items] of grouped) {
        items.forEach((item, idx) => {
          const wrapper = document.createElement("div");
          wrapper.style.position = "absolute";
          wrapper.style.left = `${item.x}px`;
          wrapper.style.pointerEvents = "none";
          wrapper.style.display = "flex";
          wrapper.style.flexDirection = "column";
          wrapper.style.alignItems = "center";
          wrapper.style.transform = "translateX(-50%)";

          const stackOffset = idx * 24;
          const hasPrice = item.price != null;

          // BUY: circle + (optional price) nằm dưới nến
          // SELL: (optional price) + circle nằm trên nến
          if (item.side === "BUY") {
            wrapper.style.top = `${item.y + 16 + stackOffset}px`;
          } else {
            wrapper.style.top = `${item.y - (hasPrice ? 44 : 26) - stackOffset}px`;
          }

          const circle = document.createElement("div");
          circle.textContent = item.digit;
          circle.style.width = "12px";
          circle.style.height = "12px";
          circle.style.minWidth = "12px";
          circle.style.borderRadius = "9999px";
          circle.style.background = item.color;
          circle.style.color = "#ffffff";
          circle.style.display = "flex";
          circle.style.alignItems = "center";
          circle.style.justifyContent = "center";
          circle.style.fontSize = "10px";
          circle.style.fontWeight = "700";
          circle.style.lineHeight = "1";
          circle.style.boxShadow = "0 2px 8px rgba(0,0,0,0.22)";

          if (item.side === "SELL" && hasPrice) {
            const price = document.createElement("div");
            price.textContent = item.price!.toFixed(2);
            price.style.marginBottom = "4px";
            price.style.padding = "1px 5px";
            price.style.borderRadius = "9999px";
            price.style.background = "rgba(15,23,42,0.88)";
            price.style.border = "1px solid rgba(255,255,255,0.08)";
            price.style.color = item.color;
            price.style.fontSize = "9px";
            price.style.fontWeight = "600";
            price.style.whiteSpace = "nowrap";
            wrapper.appendChild(price);
          }

          wrapper.appendChild(circle);

          if (item.side === "BUY" && hasPrice) {
            const price = document.createElement("div");
            price.textContent = item.price!.toFixed(2);
            price.style.marginTop = "4px";
            price.style.padding = "1px 5px";
            price.style.borderRadius = "9999px";
            price.style.background = "rgba(15,23,42,0.88)";
            price.style.border = "1px solid rgba(255,255,255,0.08)";
            price.style.color = item.color;
            price.style.fontSize = "9px";
            price.style.fontWeight = "600";
            price.style.whiteSpace = "nowrap";
            wrapper.appendChild(price);
          }

          overlay.appendChild(wrapper);
        });
      }
    };

    const formatVolume = (value: number | null | undefined) => {
      if (value == null || Number.isNaN(value)) return "--";
      return new Intl.NumberFormat("en-US", {
        maximumFractionDigits: 0,
      }).format(value);
    };

        const findLastSignalBar = () => {
      for (let i = data.bars.length - 1; i >= 0; i--) {
        const bar = data.bars[i];
        if (bar.signal_label) return bar;
      }
      return null;
    };

    const setInfoBoxContent = (bar: (typeof data.bars)[number] | null) => {
      if (!bar) {
        bar = data.bars[data.bars.length - 1] ?? null;
      }
      if (!bar) return;

      const change = bar.close - bar.open;
      const changePct = bar.open !== 0 ? (change / bar.open) * 100 : 0;
      const changeColor =
        change > 0 ? "#22c55e" : change < 0 ? "#dc2626" : "#e2e8f0";

      const hasTradeData =
        bar.entry_price != null ||
        bar.exit_price != null ||
        bar.stop_loss != null ||
        bar.target1 != null ||
        bar.target2 != null ||
        bar.target3 != null ||
        bar.target4 != null;

      const referencePrice = bar.is_holding ? bar.entry_price : bar.exit_price ?? bar.entry_price;

      const pnlPct =
        referencePrice != null && referencePrice !== 0
          ? ((bar.close - referencePrice) / referencePrice) * 100
          : null;

      const statusVerb = bar.is_holding ? "Mua" : "Bán";
      const priceVerb = bar.is_holding ? "mua" : "bán";
      const dateText = bar.is_holding
        ? bar.entry_date ?? "--"
        : bar.exit_date ?? "--";
      const displayPrice = bar.is_holding
        ? bar.entry_price
        : (bar.exit_price ?? bar.entry_price);

      const pnlText =
        pnlPct == null
          ? "--"
          : bar.is_holding
            ? `${pnlPct >= 0 ? "Lãi" : "Lỗ"} ${Math.abs(pnlPct).toFixed(2)}%`
            : pnlPct > 0
              ? `Bán sớm hơn hiện tại ${Math.abs(pnlPct).toFixed(2)}%`
              : pnlPct < 0
                ? `Bán tốt hơn hiện tại ${Math.abs(pnlPct).toFixed(2)}%`
                : "Bán ngang hiện tại";

      const pnlColor =
        pnlPct == null
          ? "#e2e8f0"
          : pnlPct >= 0
            ? "#22c55e"
            : "#dc2626";

      const tradeLine = hasTradeData
        ? `
          <div style="margin-top:6px; padding-top:6px; border-top:1px solid rgba(255,255,255,0.07); font-size:11px; line-height:1.35;">
            <div style="color:${bar.is_holding ? "#22c55e" : "#dc2626"}; font-weight:700;">
              ${statusVerb} ${dateText}
            </div>
            <div style="margin-top:1px; color:#e2e8f0;">
              Giá ${priceVerb}: <span style="font-weight:700;">${displayPrice != null ? displayPrice.toFixed(2) : "--"}</span>
              ${bar.bars_held != null ? ` · ${bar.bars_held} phiên` : ""}
            </div>
            <div style="margin-top:1px; color:${pnlColor}; font-weight:600;">
              ${pnlText}
            </div>
          </div>
        `
        : "";

      const levelLine = hasTradeData
        ? `
          <div style="margin-top:6px; padding-top:6px; border-top:1px solid rgba(255,255,255,0.07); font-size:11px; line-height:1.35;">
            <div style="color:#ef4444;">
              <span style="color:#94a3b8;">SL:</span> <span style="font-weight:700;">${bar.stop_loss != null ? bar.stop_loss.toFixed(2) : "--"}</span>
            </div>
            <div style="margin-top:1px; color:#22c55e;">
              <span style="color:#94a3b8;">T1:</span> <span style="font-weight:700;">${bar.target1 != null ? bar.target1.toFixed(2) : "--"}</span>
              <span style="margin-left:6px; color:#94a3b8;">T2:</span> <span style="font-weight:700;">${bar.target2 != null ? bar.target2.toFixed(2) : "--"}</span>
            </div>
            <div style="margin-top:1px; color:#22c55e;">
              <span style="color:#94a3b8;">T3:</span> <span style="font-weight:700;">${bar.target3 != null ? bar.target3.toFixed(2) : "--"}</span>
              <span style="margin-left:6px; color:#94a3b8;">T4:</span> <span style="font-weight:700;">${bar.target4 != null ? bar.target4.toFixed(2) : "--"}</span>
            </div>
          </div>
        `
        : "";

      const signalLine = bar.signal_label
        ? `
          <div style="margin-top:6px; padding-top:6px; border-top:1px solid rgba(255,255,255,0.07); font-size:11px; line-height:1.35;">
            <div style="color:${bar.signal_side === "SELL" ? "#dc2626" : "#22c55e"}; font-weight:700;">
              ${bar.signal_label} · ${bar.close.toFixed(2)}
            </div>
          </div>
        `
        : "";

      infoBox.innerHTML = `
        <div style="font-size:10px; letter-spacing:0.06em; text-transform:uppercase; color:#94a3b8; margin-bottom:4px;">
          ${bar.time}
        </div>
        <div style="font-size:11px; line-height:1.35;">
          <div>
            <span style="color:#94a3b8;">O:</span> <span style="color:#e2e8f0;">${bar.open.toFixed(2)}</span>
            <span style="margin-left:6px; color:#94a3b8;">H:</span> <span style="color:#e2e8f0;">${bar.high.toFixed(2)}</span>
            <span style="margin-left:6px; color:#94a3b8;">L:</span> <span style="color:#e2e8f0;">${bar.low.toFixed(2)}</span>
            <span style="margin-left:6px; color:#94a3b8;">C:</span> <span style="color:#e2e8f0;">${bar.close.toFixed(2)}</span>
          </div>
          <div style="margin-top:1px;">
            <span style="color:${changeColor}; font-weight:600;">
              ${change > 0 ? "+" : ""}${change.toFixed(2)} (${change > 0 ? "+" : ""}${changePct.toFixed(2)}%)
            </span>
            <span style="margin-left:6px; color:#94a3b8;">Vol:</span>
            <span style="color:#e2e8f0;">${formatVolume(bar.volume)}</span>
          </div>
          ${tradeLine}
          ${levelLine}
          ${signalLine}
        </div>
      `;
    };

    const crosshairHandler = (param: MouseEventParams<Time>) => {
      if (!param.point || !param.time) {
        setInfoBoxContent(null);
        return;
      }

      const key = String(param.time);
      const bar = barMap.get(key) ?? null;
      setInfoBoxContent(bar);
    };

    chart.subscribeCrosshairMove(crosshairHandler);

    chart.timeScale().fitContent();

    const visibleBars = 50;
    const from = Math.max(0, chartData.length - visibleBars);
    const to = chartData.length + 3;

    chart.timeScale().setVisibleLogicalRange({
      from,
      to,
    });

    setInfoBoxContent(data.bars[data.bars.length - 1] ?? null);
    renderCloud();
    renderOverlayMarkers();

    const handleResize = () => {
      chart.applyOptions({
        width: container.clientWidth,
        height: container.clientHeight,
      });
      renderCloud();
      renderOverlayMarkers();
    };

    const resizeObserver = new ResizeObserver(handleResize);
    resizeObserver.observe(container);

    const timeScale = chart.timeScale();
    const visibleRangeHandler = () => {
      renderCloud();
      renderOverlayMarkers();
    };
    timeScale.subscribeVisibleTimeRangeChange(visibleRangeHandler);

    return () => {
      resizeObserver.disconnect();
      timeScale.unsubscribeVisibleTimeRangeChange(visibleRangeHandler);
      chart.unsubscribeCrosshairMove(crosshairHandler);
      chart.remove();
      overlay.innerHTML = "";
      const ctx = cloudCanvas.getContext("2d");
      if (ctx) ctx.clearRect(0, 0, cloudCanvas.width, cloudCanvas.height);
    };
  }, [chartData, volumeData, data, barMap]);

  return (
    <div className="relative h-full w-full">
      <div ref={containerRef} className="h-full w-full" />

      <canvas
        ref={cloudCanvasRef}
        className="pointer-events-none absolute inset-0 z-[2]"
      />

      <div
        ref={overlayRef}
        className="pointer-events-none absolute inset-0 z-10"
      />

      <div
        ref={infoBoxRef}
        className="pointer-events-none absolute left-2 top-2 z-20 rounded-xl border border-white/10 bg-slate-950/5 px-2 py-1.5 shadow-[0_8px_30px_rgba(0,0,0,0.25)] backdrop-blur-xl md:left-3 md:top-3 md:rounded-2xl md:px-3 md:py-2"
        style={{ minWidth: 104, maxWidth: 220 }}
      />

      <div className="pointer-events-none absolute right-2 top-2 z-20 rounded-lg border border-white/10 bg-slate-950/50 px-2 py-1.5 shadow-[0_6px_24px_rgba(0,0,0,0.2)] backdrop-blur-xl md:right-3 md:top-3 md:px-2.5">
        <div className="hidden sm:grid grid-cols-2 gap-x-2.5 gap-y-1 text-[9px] md:text-[10px]">
          <LegendDot label="MA10" color="#f472b6" />
          <LegendDot label="MA20" color="#ef4444" />
          <LegendDot label="MA50" color="#60a5fa" />
          <LegendDot label="MA150" color="#a78bfa" />
          <LegendDot label="MA200" color="#facc15" />
          <LegendDot label="Trail" color="#f97316" />
          <LegendDot label="Base" color="#22c55e" />
        </div>
      </div>
    </div>
  );
}

function LegendDot({ label, color }: { label: string; color: string }) {
  return (
    <div className="flex items-center gap-1 whitespace-nowrap">
      <span
        className="h-1.5 w-1.5 rounded-full"
        style={{ backgroundColor: color }}
      />
      <span className="text-slate-200">{label}</span>
    </div>
  );
}
