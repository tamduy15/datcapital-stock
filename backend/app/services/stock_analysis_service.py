from __future__ import annotations

from typing import Any

import pandas as pd
from vnstock_data import Market

from app.services.signal_engine.afl_port_short_term import run_short_term_engine
from app.services.signal_engine.afl_port_mid_term import run_mid_term_engine
from app.services.signal_engine.snapshot_builder import build_signal_snapshot_from_engine


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
        return float(value)
    except Exception:
        return None


def _normalize_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()

    column_map = {
        "time": ["time", "date", "trading_date"],
        "open": ["open", "open_price"],
        "high": ["high", "high_price"],
        "low": ["low", "low_price"],
        "close": ["close", "close_price"],
        "volume": ["volume", "total_volume"],
    }

    normalized = {}
    for target, candidates in column_map.items():
        for col in candidates:
            if col in out.columns:
                normalized[target] = out[col]
                break

    result = pd.DataFrame(normalized)

    for col in ["open", "high", "low", "close", "volume"]:
        if col in result.columns:
            result[col] = result[col].apply(_safe_float)

    if "time" in result.columns:
        result["time"] = pd.to_datetime(result["time"]).dt.strftime("%Y-%m-%d")

    return result.dropna(subset=["time", "open", "high", "low", "close"], how="any")


def _load_engine_df(symbol: str, mode: str, timeframe: str) -> pd.DataFrame:
    interval_map = {
        "D": "1D",
        "W": "1W",
        "M": "1M",
    }
    interval = interval_map.get(timeframe.upper(), "1D")

    market = Market()
    raw_df = market.equity(symbol.upper()).ohlcv(start="2016-01-01", interval=interval)
    df = _normalize_ohlcv(raw_df)

    if mode == "short":
        return run_short_term_engine(df)
    return run_mid_term_engine(df)


def _format_price(value: float | None) -> str:
    return f"{value:.2f}" if value is not None else "--"

def _score_quality(
    *,
    close: float | None,
    ma20: float | None,
    ma50: float | None,
    ma150: float | None,
    ma200: float | None,
    volume: float | None,
    avg_vol: float | None,
    trailing_stop: float | None,
    signal_code: str | None,
    base_tight: bool,
) -> dict:
    score = 0
    reasons = []
    risks = []

    if close is not None and ma20 is not None and ma50 is not None and close > ma20 > ma50:
        score += 2
        reasons.append("Giá đang nằm trên MA20 và MA50, cho thấy cấu trúc xu hướng ngắn và trung hạn tích cực.")
    else:
        risks.append("Cấu trúc giá chưa thật sự đứng trên MA20/MA50, nên độ tin cậy của xu hướng chưa cao.")

    if close is not None and ma150 is not None and ma200 is not None and close > ma150 and close > ma200:
        score += 1
        reasons.append("Giá đang nằm trên các đường MA dài hạn, hỗ trợ cho xu hướng nền.")
    else:
        risks.append("Xu hướng dài hạn chưa đồng thuận hoàn toàn.")

    if volume is not None and avg_vol is not None:
        if volume > avg_vol:
            score += 1
            reasons.append("Khối lượng đang cao hơn trung bình, cho thấy dòng tiền xác nhận.")
        else:
            risks.append("Khối lượng chưa vượt trung bình, tín hiệu cần thêm xác nhận dòng tiền.")

    if base_tight:
        score += 1
        reasons.append("Nền giá đang chặt, phù hợp với trạng thái tích lũy/hấp thụ cung.")
    else:
        risks.append("Nền giá chưa đủ chặt, nguy cơ nhiễu hoặc false breakout cao hơn.")

    if trailing_stop is not None and close is not None:
        if close > trailing_stop:
            score += 1
            reasons.append("Giá vẫn nằm trên trailing stop, trạng thái quản trị chưa bị phá vỡ.")
        else:
            risks.append("Giá đã ở sát hoặc dưới trailing stop, biên an toàn không còn nhiều.")

    if signal_code in {"BUY2", "BUY3_PURPLE", "BUY3_GOLD"}:
        score += 1
        reasons.append("Tín hiệu hiện tại thuộc nhóm tín hiệu mạnh của hệ thống.")
    elif signal_code in {"SELL1", "SELL2"}:
        risks.append("Tín hiệu gần nhất là tín hiệu bán, ưu tiên bảo toàn vốn hơn là mở vị thế mới.")

    if score >= 6:
        quality = "Rất tốt"
    elif score >= 4:
        quality = "Khá"
    elif score >= 2:
        quality = "Trung bình"
    else:
        quality = "Thấp"

    return {
        "score": score,
        "quality": quality,
        "reasons": reasons,
        "risks": risks,
    }


def _build_priority_action(
    *,
    holding: bool,
    signal_code: str | None,
    close: float | None,
    stop_loss: float | None,
    trailing_stop: float | None,
    target1: float | None,
    target2: float | None,
) -> str:
    if holding:
        if close is not None and trailing_stop is not None and close <= trailing_stop:
            return "Ưu tiên số 1 hiện tại là bảo vệ thành quả hoặc hạ tỷ trọng vì giá đã chạm vùng trailing stop."
        if close is not None and target1 is not None and close < target1:
            return "Ưu tiên số 1 hiện tại là tiếp tục nắm giữ có kiểm soát, quan sát phản ứng của giá khi tiếp cận T1."
        if close is not None and target1 is not None and close >= target1:
            return "Ưu tiên số 1 hiện tại là quản trị vị thế chủ động: theo dõi khả năng vượt T1/T2 và cân nhắc chốt từng phần nếu xuất hiện suy yếu."
        return "Ưu tiên số 1 hiện tại là giữ kỷ luật quản trị quanh stoploss và trailing stop."

    if signal_code in {"BUY1", "BUY1_MA20", "BUY1_MA50", "BUY2", "BUY3_PURPLE", "BUY3_GOLD", "BUY_CROSS_TRAIL"}:
        return "Ưu tiên số 1 hiện tại là chờ tín hiệu mua thực thi xác nhận đầy đủ, tránh vào sớm khi thanh khoản chưa ủng hộ."
    if signal_code in {"SELL1", "SELL2"}:
        return "Ưu tiên số 1 hiện tại là đứng ngoài quan sát, chưa vội tìm điểm mua mới cho tới khi hệ thống cho tín hiệu xác nhận lại."
    return "Ưu tiên số 1 hiện tại là theo dõi vùng nền và chờ tín hiệu xác nhận mới từ hệ thống."

    
def build_signal_narrative(symbol: str, mode: str = "mid", timeframe: str = "D") -> dict:
    engine_df = _load_engine_df(symbol, mode, timeframe)
    if engine_df.empty:
        return {
            "recommendation_label": "Không có dữ liệu",
            "recommendation_reason": "Chưa có dữ liệu để phân tích.",
            "trend_summary": "",
            "price_action_summary": "",
            "support_resistance_summary": "",
            "money_flow_summary": "",
            "indicator_summary": "",
            "final_assessment_summary": "",
            "deep_insight_summary": "",
            "market_context_summary": "",
            "execution_note": "",
            "positioning_summary": "",
            "invalid_condition_summary": "",
            "priority_action": "",
            "strengths": [],
            "risks": [],
            "trade_scenarios": [],
            "signal_snapshot": {},
            "position": {},
        }

    snapshot = build_signal_snapshot_from_engine(engine_df, mode=mode)
    last = engine_df.iloc[-1]

    close = _safe_float(last.get("close"))
    open_ = _safe_float(last.get("open"))
    high = _safe_float(last.get("high"))
    low = _safe_float(last.get("low"))
    volume = _safe_float(last.get("volume"))

    ma10 = _safe_float(last.get("ma10"))
    ma20 = _safe_float(last.get("ma20"))
    ma50 = _safe_float(last.get("ma50"))
    ma150 = _safe_float(last.get("ma150"))
    ma200 = _safe_float(last.get("ma200"))

    trailing_stop = _safe_float(last.get("trailing_stop"))
    high_range = _safe_float(last.get("high_range") if "high_range" in engine_df.columns else last.get("highRange"))
    low_range = _safe_float(last.get("low_range") if "low_range" in engine_df.columns else last.get("lowRange"))
    avg_vol = _safe_float(last.get("avg_vol") if "avg_vol" in engine_df.columns else last.get("avgVol"))
    base_tight = bool(last.get("base_tight", False) if "base_tight" in engine_df.columns else last.get("baseTight", False))

    holding = bool(snapshot.get("holding") or False)
    signal_code = snapshot.get("signal_code")
    entry_price = _safe_float(snapshot.get("entry_price"))
    stop_loss = _safe_float(snapshot.get("stop_loss"))
    target1 = _safe_float(snapshot.get("target1"))
    target2 = _safe_float(snapshot.get("target2"))
    target3 = _safe_float(snapshot.get("target3"))
    target4 = _safe_float(snapshot.get("target4"))

    pnl_pct = None
    if close is not None and entry_price not in (None, 0):
        pnl_pct = ((close - entry_price) / entry_price) * 100

    quality = _score_quality(
        close=close,
        ma20=ma20,
        ma50=ma50,
        ma150=ma150,
        ma200=ma200,
        volume=volume,
        avg_vol=avg_vol,
        trailing_stop=trailing_stop,
        signal_code=signal_code,
        base_tight=base_tight,
    )

    if holding and quality["score"] >= 4:
        recommendation_label = "Tiếp tục nắm giữ"
    elif holding:
        recommendation_label = "Nắm giữ thận trọng"
    elif signal_code in {"BUY1", "BUY1_MA20", "BUY1_MA50", "BUY2", "BUY3_PURPLE", "BUY3_GOLD", "BUY_CROSS_TRAIL"} and quality["score"] >= 3:
        recommendation_label = "Có thể mua"
    elif signal_code in {"BUY1", "BUY1_MA20", "BUY1_MA50", "BUY2", "BUY3_PURPLE", "BUY3_GOLD", "BUY_CROSS_TRAIL"}:
        recommendation_label = "Chờ xác nhận thêm"
    elif signal_code in {"SELL1", "SELL2"}:
        recommendation_label = "Hạn chế mua mới"
    else:
        recommendation_label = "Quan sát"

    recommendation_reason_parts = []
    if signal_code:
        recommendation_reason_parts.append(f"Tín hiệu gần nhất của hệ thống là {signal_code}.")
    recommendation_reason_parts.extend(quality["reasons"][:2])
    if quality["risks"]:
        recommendation_reason_parts.append(f"Điểm cần lưu ý nhất là: {quality['risks'][0]}")
    recommendation_reason = " ".join(recommendation_reason_parts)

    trend_summary = (
        f"Giá hiện tại {_format_price(close)} đang so với MA10 {_format_price(ma10)}, "
        f"MA20 {_format_price(ma20)}, MA50 {_format_price(ma50)}, "
        f"MA150 {_format_price(ma150)} và MA200 {_format_price(ma200)}. "
    )

    if close is not None and ma20 is not None and ma50 is not None and close > ma20 > ma50:
        trend_summary += "Cấu trúc ngắn và trung hạn đang đồng thuận theo hướng tăng. "
    elif close is not None and ma20 is not None and ma50 is not None and close < ma20 < ma50:
        trend_summary += "Cấu trúc ngắn và trung hạn đang nghiêng theo hướng suy yếu. "
    else:
        trend_summary += "Cấu trúc xu hướng hiện ở trạng thái đan xen và chưa đồng thuận hoàn toàn. "

    if close is not None and ma150 is not None and ma200 is not None:
        if close > ma150 and close > ma200:
            trend_summary += "Xu hướng nền dài hạn vẫn đóng vai trò nâng đỡ."
        else:
            trend_summary += "Xu hướng nền dài hạn chưa thật sự là điểm tựa mạnh."

    price_action_bits = [
        f"Biên dao động gần nhất của giá nằm trong vùng {_format_price(low)} - {_format_price(high)}."
    ]
    if high_range is not None and low_range is not None:
        price_action_bits.append(
            f"Vùng nền quan sát của hệ thống hiện vào khoảng {_format_price(low_range)} - {_format_price(high_range)}."
        )
    if base_tight:
        price_action_bits.append(
            "Nền giá đang đủ chặt, đây là điều kiện quan trọng vì nó phản ánh áp lực cung không còn lan rộng và tạo xác suất tốt hơn cho một nhịp bứt phá bền."
        )
    else:
        price_action_bits.append(
            "Nền giá chưa đủ chặt, nên dù có tín hiệu sớm thì xác suất nhiễu hoặc breakout thiếu bền vẫn còn đáng lưu ý."
        )

    if signal_code in {"BUY3_PURPLE", "BUY3_GOLD"}:
        price_action_bits.append("Tín hiệu hiện tại thuộc nhóm breakout/pivot, cần theo dõi phản ứng giá quanh vùng breakout thay vì chỉ nhìn vào độ tăng của một phiên.")
    elif signal_code in {"BUY1", "BUY1_MA20", "BUY1_MA50"}:
        price_action_bits.append("Tín hiệu hiện tại thiên về phản ứng bật lại trên hỗ trợ động, phù hợp hơn với chiến lược mua khi giá giữ được nền.")
    elif signal_code in {"SELL1", "SELL2"}:
        price_action_bits.append("Tín hiệu hiện tại phản ánh việc giá đã suy yếu khỏi vùng hỗ trợ hoặc mất động lượng tăng.")
    price_action_summary = " ".join(price_action_bits)

    support_resistance_summary = (
        f"Vùng quản trị rủi ro hiện tại nằm quanh stoploss {_format_price(stop_loss)}"
        f"{' và trailing stop ' + _format_price(trailing_stop) if trailing_stop is not None else ''}. "
        f"Các mốc kỳ vọng phía trên là T1 {_format_price(target1)}, T2 {_format_price(target2)}, "
        f"T3 {_format_price(target3)}, T4 {_format_price(target4)}. "
    )
    if entry_price is not None:
        support_resistance_summary += f"Giá vốn tham chiếu của vị thế nằm quanh {_format_price(entry_price)}. "
    if high_range is not None and low_range is not None:
        support_resistance_summary += (
            f"Vùng nền {_format_price(low_range)} - {_format_price(high_range)} hiện là vùng quyết định xem cổ phiếu đang giữ nền hay đang đánh mất cấu trúc."
        )

    if volume is not None and avg_vol is not None:
        if volume > avg_vol * 1.2:
            money_flow_summary = (
                f"Khối lượng đạt {volume:,.0f}, vượt khá rõ mức trung bình 15 phiên {avg_vol:,.0f}. "
                "Đây là tín hiệu tích cực vì dòng tiền không chỉ xuất hiện mà còn đủ mạnh để xác nhận nhịp vận động của giá."
            )
        elif volume > avg_vol:
            money_flow_summary = (
                f"Khối lượng {volume:,.0f} đang nhỉnh hơn trung bình 15 phiên {avg_vol:,.0f}. "
                "Dòng tiền có cải thiện nhưng chưa phải trạng thái bùng nổ."
            )
        else:
            money_flow_summary = (
                f"Khối lượng {volume:,.0f} vẫn thấp hơn hoặc chỉ ngang mức trung bình 15 phiên {avg_vol:,.0f}. "
                "Điều này khiến tín hiệu hiện tại cần thêm một phiên xác nhận tốt hơn từ thanh khoản."
            )
    else:
        money_flow_summary = "Chưa có đủ dữ liệu để kết luận sâu về chất lượng dòng tiền."

    indicator_parts = []
    if signal_code:
        indicator_parts.append(f"Hệ thống đang nhận diện tín hiệu {signal_code}.")
    if signal_code == "BUY2":
        indicator_parts.append("Pocket Pivot là điểm cộng đáng chú ý vì nó hàm ý lực cầu chủ động đang hấp thụ cung tốt.")
    if signal_code in {"BUY3_PURPLE", "BUY3_GOLD"}:
        indicator_parts.append("Breakout/pivot khỏi nền giá là loại tín hiệu đáng giá nhất khi đi kèm nền chặt và thanh khoản xác nhận.")
    if signal_code in {"SELL1", "SELL2"}:
        indicator_parts.append("Tín hiệu bán cho thấy ưu tiên hiện tại không còn là tối ưu lợi nhuận mà là bảo vệ vốn và kỷ luật thoát lệnh.")
    if trailing_stop is not None:
        indicator_parts.append(f"Trailing stop hiện ở {_format_price(trailing_stop)}, đóng vai trò là đường quản trị vị thế động.")
    if pnl_pct is not None and holding:
        indicator_parts.append(f"Hiệu suất hiện tại của vị thế so với giá vốn là {pnl_pct:+.2f}%.")
    indicator_summary = " ".join(indicator_parts)

    if signal_code in {"BUY3_PURPLE", "BUY3_GOLD"}:
        market_context_summary = (
            "Đây là tín hiệu hệ thống thiên về breakout khỏi nền giá. Giá trị của tín hiệu hệ thống này không nằm ở việc giá tăng nhanh đến đâu, "
            "mà nằm ở chỗ nền trước đó có đủ chặt và thanh khoản breakout có đủ xác nhận hay không."
        )
    elif signal_code in {"BUY1", "BUY1_MA20", "BUY1_MA50", "BUY_CROSS_TRAIL"}:
        market_context_summary = (
            "Đây là tín hiệu hệ thống phản ứng lại trên hỗ trợ động, phù hợp hơn với phong cách mua khi cổ phiếu giữ được nền "
            "và bật lại từ vùng MA thay vì mua đuổi sau các phiên mở rộng biên."
        )
    elif signal_code in {"SELL1", "SELL2"}:
        market_context_summary = (
            "Đây không còn là bối cảnh tối ưu để tìm điểm mua mới. Trọng tâm lúc này là bảo toàn vốn, "
            "đánh giá lại cấu trúc giá và chờ hệ thống tái xác nhận."
        )
    else:
        market_context_summary = (
            "Đây là trạng thái theo dõi nhiều hơn là trạng thái hành động mạnh. Điều quan trọng là chờ hệ thống "
            "xác nhận rõ ràng giữa giá, nền và thanh khoản."
        )

    if holding and pnl_pct is not None:
        if pnl_pct < 3:
            positioning_summary = (
                "Vị thế hiện đang ở giai đoạn đầu sau khi kích hoạt tín hiệu. Đây là giai đoạn cần ưu tiên quan sát "
                "khả năng giữ nền và độ ổn định của dòng tiền hơn là kỳ vọng lợi nhuận lớn ngay."
            )
        elif pnl_pct < 10:
            positioning_summary = (
                "Vị thế đang vận động đúng hướng sau khi vào lệnh. Trọng tâm hiện tại là bảo vệ cấu trúc tăng và "
                "theo dõi phản ứng quanh các mục tiêu gần."
            )
        else:
            positioning_summary = (
                "Vị thế đã đi được một đoạn đủ rõ theo hướng có lợi. Ở giai đoạn này, câu chuyện không còn là có đúng tín hiệu hay không, "
                "mà là quản trị lợi nhuận sao cho không đánh đổi thành quả đã có."
            )
    elif holding:
        positioning_summary = (
            "Vị thế đang được giữ theo hệ thống, nhưng cần theo dõi sát để xác nhận đây là nhịp đi tiếp hay chỉ là hồi kỹ thuật."
        )
    else:
        positioning_summary = (
            "Hiện cổ phiếu chưa ở trạng thái nắm giữ. Điều cần quan tâm không phải là đoán đáy/đỉnh, "
            "mà là chờ thời điểm hệ thống cho lại một điểm vào có xác suất tốt."
        )

    execution_note = (
        f"Nếu đang có vị thế, ưu tiên lớn nhất là giữ kỷ luật quanh stoploss {_format_price(stop_loss)}"
        f"{' và trailing stop ' + _format_price(trailing_stop) if trailing_stop is not None else ''}. "
        "Nếu chưa có vị thế, chỉ nên hành động khi tín hiệu thực thi xuất hiện đủ rõ, tránh vào sớm theo cảm giác."
    )

    invalid_condition_summary = (
        f"Luận điểm hiện tại sẽ yếu đi rõ rệt nếu giá đóng cửa dưới vùng quản trị {_format_price(stop_loss)}"
        f"{' hoặc dưới trailing stop ' + _format_price(trailing_stop) if trailing_stop is not None else ''}. "
        "Ngoài ra, nếu thanh khoản không duy trì được trên nền xác nhận, xác suất false breakout hoặc thất bại của tín hiệu hệ thống sẽ tăng lên."
    )

    deep_insight_summary = (
        f"Điểm đáng giá nhất của tín hiệu hệ thống hiện tại là chất lượng nền và mức độ đồng thuận giữa giá với các đường MA. "
        f"Chất lượng tín hiệu hệ thống được đánh giá ở mức {quality['quality'].lower()} "
        f"(điểm {quality['score']}/7). "
    )
    if quality["reasons"]:
        deep_insight_summary += "Những yếu tố ủng hộ chính gồm: " + " ".join(quality["reasons"][:2]) + " "
    if quality["risks"]:
        deep_insight_summary += "Rủi ro đáng lưu ý nhất hiện tại là: " + quality["risks"][0]

    final_assessment_summary = (
        "Nhìn tổng thể, đây không chỉ là câu chuyện giá tăng hay giảm trong một vài phiên, "
        "mà là câu chuyện chất lượng của toàn bộ tín hiệu hệ thống. "
    )
    if holding:
        final_assessment_summary += (
            f"Khi cổ phiếu còn giữ được nền và còn đứng trên vùng quản trị {_format_price(stop_loss)}"
            f"{' / ' + _format_price(trailing_stop) if trailing_stop is not None else ''}, "
            "luận điểm nắm giữ vẫn còn giá trị. "
        )
    else:
        final_assessment_summary += (
            "Ở thời điểm hiện tại, sự kiên nhẫn để chờ tín hiệu đúng thường có giá trị hơn việc cố hành động sớm. "
        )
    final_assessment_summary += (
        "Nhà đầu tư nên đọc tín hiệu hệ thống này theo hướng xác suất: khi nền, xu hướng và dòng tiền cùng đồng thuận thì cơ hội rõ ràng hơn; "
        "khi một trong ba trụ cột này suy yếu, ưu tiên phải chuyển sang phòng thủ."
    )

    priority_action = _build_priority_action(
        holding=holding,
        signal_code=signal_code,
        close=close,
        stop_loss=stop_loss,
        trailing_stop=trailing_stop,
        target1=target1,
        target2=target2,
    )

    trade_scenarios = []
    if holding:
        trade_scenarios.append(
            {
                "title": "Kịch bản tích cực",
                "description": f"Nếu giá tiếp tục đứng trên {_format_price(trailing_stop)} và tiến dần lên {_format_price(target1)} rồi {_format_price(target2)}, vị thế có thể tiếp tục nắm giữ theo nguyên tắc hệ thống."
            }
        )
        trade_scenarios.append(
            {
                "title": "Kịch bản cần thận trọng",
                "description": f"Nếu giá suy yếu về sát vùng {_format_price(stop_loss)} hoặc đóng cửa dưới trailing stop, ưu tiên chuyển sang trạng thái phòng thủ và giảm rủi ro."
            }
        )
    else:
        trade_scenarios.append(
            {
                "title": "Kịch bản mua lại / mua mới",
                "description": f"Nếu giá giữ nền và tái kích hoạt tín hiệu mua với thanh khoản xác nhận, vùng {_format_price(low_range)} - {_format_price(high_range)} sẽ là vùng cần theo dõi chặt."
            }
        )
        trade_scenarios.append(
            {
                "title": "Kịch bản tiếp tục quan sát",
                "description": "Nếu tín hiệu chưa đủ đồng thuận giữa giá, nền và thanh khoản, ưu tiên chờ thêm một nhịp xác nhận thay vì hành động sớm."
            }
        )
        trade_scenarios.append(
            {
                "title": "Kịch bản tiêu cực",
                "description": f"Nếu giá phá hẳn cấu trúc nền hoặc không giữ được vùng quản trị {_format_price(stop_loss)}, xác suất nhiễu tăng lên và không nên vội mở vị thế."
            }
        )

    return {
        "recommendation_label": recommendation_label,
        "recommendation_reason": recommendation_reason,
        "trend_summary": trend_summary,
        "price_action_summary": price_action_summary,
        "support_resistance_summary": support_resistance_summary,
        "money_flow_summary": money_flow_summary,
        "indicator_summary": indicator_summary,
        "final_assessment_summary": final_assessment_summary,
        "deep_insight_summary": deep_insight_summary,
        "market_context_summary": market_context_summary,
        "execution_note": execution_note,
        "positioning_summary": positioning_summary,
        "invalid_condition_summary": invalid_condition_summary,
        "priority_action": priority_action,
        "strengths": quality["reasons"],
        "risks": quality["risks"],
        "trade_scenarios": trade_scenarios,
        "signal_snapshot": snapshot,
        "position": {
            "holding": holding,
            "entry_price": entry_price,
            "pnl_pct": round(pnl_pct, 2) if pnl_pct is not None else None,
            "stop_loss": stop_loss,
            "target1": target1,
            "target2": target2,
            "target3": target3,
            "target4": target4,
            "trailing_stop": trailing_stop,
            "signal_code": signal_code,
            "quality_score": quality["score"],
            "quality_label": quality["quality"],
        },
    }

