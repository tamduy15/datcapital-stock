from __future__ import annotations

from typing import Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from app.db.duckdb import get_duckdb_connection
from app.db.repos.news_article_repo import update_news_article_image


HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36"
}


def _domain_of(url: str) -> str:
    try:
        return urlparse(url).netloc.lower()
    except Exception:
        return ""


def _pick_meta_image(soup: BeautifulSoup, page_url: str) -> Optional[str]:
    selectors = [
        ("meta", {"property": "og:image"}, "content"),
        ("meta", {"name": "twitter:image"}, "content"),
        ("meta", {"itemprop": "image"}, "content"),
        ("link", {"rel": "image_src"}, "href"),
    ]

    for tag_name, attrs, field in selectors:
        tag = soup.find(tag_name, attrs=attrs)
        if not tag:
            continue

        value = tag.get(field)
        if value:
            return urljoin(page_url, value)

    return None


def _extract_src_from_img(img, page_url: str) -> Optional[str]:
    src = (
        img.get("src")
        or img.get("data-src")
        or img.get("data-original")
        or img.get("data-lazy-src")
    )

    if not src:
        srcset = img.get("srcset")
        if srcset:
            first = srcset.split(",")[0].strip().split(" ")[0].strip()
            if first:
                src = first

    if not src:
        return None

    return urljoin(page_url, src)


def _is_bad_image_url(src: str) -> bool:
    lowered = src.lower()
    bad_tokens = [
        "logo",
        "icon",
        "sprite",
        "banner-ads",
        "/ads/",
        "doubleclick",
        "googlesyndication",
    ]
    return any(token in lowered for token in bad_tokens)


def _first_content_image(soup: BeautifulSoup, page_url: str) -> Optional[str]:
    preferred_selectors = [
        "article img",
        ".article-content img",
        ".contentdetail img",
        ".newscontent img",
        ".detail-content img",
        ".vietstock-content img",
        ".post-content img",
        ".entry-content img",
        "figure img",
    ]

    for selector in preferred_selectors:
        for img in soup.select(selector):
            src = _extract_src_from_img(img, page_url)
            if not src:
                continue
            if _is_bad_image_url(src):
                continue
            return src

    for img in soup.find_all("img"):
        src = _extract_src_from_img(img, page_url)
        if not src:
            continue
        if _is_bad_image_url(src):
            continue

        width = img.get("width")
        height = img.get("height")
        try:
            if width and int(width) < 120:
                continue
            if height and int(height) < 80:
                continue
        except Exception:
            pass

        return src

    return None


def _extract_vietstock_image(soup: BeautifulSoup, page_url: str) -> Optional[str]:
    image = _pick_meta_image(soup, page_url)
    if image:
        return image

    vietstock_selectors = [
        "figure img",
        ".contentdetail img",
        ".newscontent img",
        ".detail-content img",
        "article img",
    ]

    for selector in vietstock_selectors:
        for img in soup.select(selector):
            src = _extract_src_from_img(img, page_url)
            if not src:
                continue
            if _is_bad_image_url(src):
                continue
            return src

    return None


def _extract_image(article_url: str) -> Optional[str]:
    try:
        response = requests.get(article_url, headers=HEADERS, timeout=12)
        response.raise_for_status()
    except Exception as exc:
        print(f"fetch failed {article_url}: {exc}")
        return None

    soup = BeautifulSoup(response.text, "html.parser")
    domain = _domain_of(article_url)

    if "vietstock" in domain:
        image = _extract_vietstock_image(soup, article_url)
        if image:
            return image

    image = _pick_meta_image(soup, article_url)
    if image:
        return image

    image = _first_content_image(soup, article_url)
    if image:
        return image

    return None


def main(limit: int = 50):
    with get_duckdb_connection() as con:
        rows = con.execute(
            """
            SELECT url, source
            FROM news_article_cache
            WHERE image_url_final IS NULL OR trim(image_url_final) = ''
            ORDER BY published_at_ts DESC NULLS LAST, fetched_at DESC
            LIMIT ?
            """,
            [limit],
        ).fetchall()

    print(f"need_enrich={len(rows)}")

    updated = 0
    for url, source in rows:
        image_url = _extract_image(url)
        if image_url:
            update_news_article_image(url, image_url)
            updated += 1
            print(f"ok {source}: {url} -> {image_url}")
        else:
            print(f"no-image {source}: {url}")

    print(f"Done. updated={updated}")


if __name__ == "__main__":
    main()