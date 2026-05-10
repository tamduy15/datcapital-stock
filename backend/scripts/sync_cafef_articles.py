from __future__ import annotations

from app.db.repos.news_article_repo import upsert_news_articles
from vnstock_news import BatchCrawler


ALLOWED_CATEGORY_KEYWORDS = [
    "chứng khoán",
    "thị trường",
    "đầu tư",
    "tài chính",
    "ngân hàng",
    "doanh nghiệp",
    "vĩ mô",
    "kinh tế",
    "bất động sản",
    "hàng hóa",
    "tiền tệ",
    "lãi suất",
    "tỷ giá",
    "quỹ",
    "bảo hiểm",
]

ALLOWED_TEXT_KEYWORDS = [
    "chứng khoán",
    "cổ phiếu",
    "thị trường",
    "đầu tư",
    "nhà đầu tư",
    "doanh nghiệp",
    "ngân hàng",
    "tài chính",
    "bất động sản",
    "vn-index",
    "vnindex",
    "vn30",
    "hnx",
    "upcom",
    "trái phiếu",
    "lãi suất",
    "tỷ giá",
    "quý i",
    "quý ii",
    "quý iii",
    "quý iv",
    "kết quả kinh doanh",
    "vĩ mô",
    "giá vàng",
    "usd",
    "fed",
]

BLOCK_TEXT_KEYWORDS = [
    "lifestyle",
    "sống",
    "đời sống",
    "giải trí",
    "showbiz",
    "du lịch",
    "ẩm thực",
    "sức khỏe",
    "thể thao",
    "xe",
    "phái đẹp",
    "đẹp",
    "mẹo vặt",
]


def _normalize_datetime(value):
    try:
        if value is None:
            return None
        if hasattr(value, "to_pydatetime"):
            return value.to_pydatetime()
        return value
    except Exception:
        return None


def _safe_text(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _build_summary(row) -> str | None:
    for key in ["short_description", "description", "content"]:
        value = _safe_text(row.get(key))
        if value:
            compact = " ".join(value.split())
            return compact[:280] + "..." if len(compact) > 280 else compact
    return None


def _contains_any(text: str, keywords: list[str]) -> bool:
    lowered = text.lower()
    return any(keyword in lowered for keyword in keywords)


def _is_relevant_article(row) -> bool:
    title = _safe_text(row.get("title")) or ""
    category = _safe_text(row.get("category")) or ""
    summary = _build_summary(row) or ""

    title_l = title.lower()
    category_l = category.lower()
    summary_l = summary.lower()

    combined = " ".join([title_l, category_l, summary_l])

    if _contains_any(combined, BLOCK_TEXT_KEYWORDS):
        return False

    if _contains_any(category_l, ALLOWED_CATEGORY_KEYWORDS):
        return True

    if _contains_any(combined, ALLOWED_TEXT_KEYWORDS):
        return True

    return False


def main():
    crawler = BatchCrawler(site_name="cafef", request_delay=1.0)
    articles_df = crawler.fetch_articles(limit=150)

    if articles_df is None or articles_df.empty:
        print("cafef empty")
        return

    rows: list[tuple] = []
    dropped = 0

    for _, row in articles_df.iterrows():
        if not _is_relevant_article(row):
            dropped += 1
            continue

        url = _safe_text(row.get("url"))
        title = _safe_text(row.get("title"))
        if not url or not title:
            continue

        published_at_ts = _normalize_datetime(row.get("publish_time"))
        published_at = _safe_text(row.get("publish_time"))

        image_url = _safe_text(row.get("image_url"))

        rows.append(
            (
                url,
                title,
                _build_summary(row),
                "cafef",
                published_at,
                published_at_ts,
                _safe_text(row.get("category")),
                image_url,
                image_url,
                image_url,
            )
        )

    upsert_news_articles(rows)
    print(f"cafef upserted={len(rows)} dropped={dropped}")


if __name__ == "__main__":
    main()