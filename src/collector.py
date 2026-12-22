"""Google News RSS collector with 24h filtering and fuzzy title deduplication."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
import html
import logging
import re
from time import struct_time
from urllib.parse import quote_plus

import feedparser
import requests

from src.config import AppConfig, KST

logger = logging.getLogger(__name__)

GOOGLE_NEWS_RSS_URL = "https://news.google.com/rss/search?q={query}&hl=ko&gl=KR&ceid=KR:ko"
REQUEST_TIMEOUT_SECONDS = 15
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


@dataclass
class Article:
    title: str
    clean_title: str
    link: str
    source: str
    published_at: datetime
    published_str: str
    summary: str
    keyword: str


@dataclass
class CollectedNews:
    industry: list[Article]
    companies: dict[str, list[Article]]


def _strip_html(raw_html: str) -> str:
    """Remove HTML tags and normalize whitespace from RSS snippet text."""
    if not raw_html:
        return ""
    unescaped = html.unescape(raw_html)
    without_tags = re.sub(r"<[^>]+>", " ", unescaped)
    return re.sub(r"\s+", " ", without_tags).strip()


def _split_title_and_source(raw_title: str, fallback_source: str = "") -> tuple[str, str]:
    """Extract clean title and publisher from Google News 'Title - Publisher' format."""
    title = html.unescape(raw_title or "").strip()
    source = (fallback_source or "").strip()

    if " - " in title:
        head, tail = title.rsplit(" - ", 1)
        if tail.strip():
            title = head.strip()
            if not source:
                source = tail.strip()

    return title, source or "Google News"


def _normalize_for_similarity(title: str) -> str:
    """Normalize Korean/English title for fuzzy duplicate detection."""
    lowered = title.lower()
    # Remove brackets like [단독], (종합) and punctuation
    cleaned = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", lowered)
    cleaned = re.sub(r"[^0-9a-z가-힣\s]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _parse_entry_time(entry: feedparser.FeedParserDict) -> datetime | None:
    """Convert feedparser struct_time to UTC datetime."""
    parsed: struct_time | None = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return None
    try:
        return datetime(
            parsed.tm_year,
            parsed.tm_mon,
            parsed.tm_mday,
            parsed.tm_hour,
            parsed.tm_min,
            parsed.tm_sec,
            tzinfo=timezone.utc,
        )
    except Exception:
        return None


def fetch_rss_for_keyword(
    keyword: str,
    hours_limit: int,
    max_articles: int,
    now_utc: datetime | None = None,
) -> list[Article]:
    """Fetch recent Google News RSS articles for a single keyword.

    Never raises on network/parsing failures; logs a warning and returns an empty list.
    """
    url = GOOGLE_NEWS_RSS_URL.format(query=quote_plus(keyword))
    reference_now = now_utc or datetime.now(timezone.utc)
    cutoff = reference_now - timedelta(hours=hours_limit)

    try:
        response = requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        feed = feedparser.parse(response.content)
    except Exception as exc:
        logger.warning("RSS 수집 실패 (키워드: '%s'): %s", keyword, exc)
        return []

    if getattr(feed, "bozo", False) and not feed.entries:
        logger.warning("RSS 파싱 경고 (키워드: '%s'): %s", keyword, getattr(feed, "bozo_exception", "unknown"))
        return []

    recent_articles: list[Article] = []
    for entry in feed.entries:
        try:
            published_utc = _parse_entry_time(entry)
            if published_utc is None or published_utc < cutoff:
                continue

            published_kst = published_utc.astimezone(KST)
            entry_source = ""
            if isinstance(entry.get("source"), dict):
                entry_source = str(entry["source"].get("title", "")).strip()

            clean_title, source = _split_title_and_source(str(entry.get("title", "")), entry_source)
            link = str(entry.get("link", "")).strip()
            if not clean_title or not link:
                continue

            snippet = _strip_html(str(entry.get("summary", "") or entry.get("description", "")))
            recent_articles.append(
                Article(
                    title=str(entry.get("title", "")).strip(),
                    clean_title=clean_title,
                    link=link,
                    source=source,
                    published_at=published_kst,
                    published_str=published_kst.strftime("%Y-%m-%d %H:%M KST"),
                    summary=snippet,
                    keyword=keyword,
                )
            )
        except Exception as exc:
            logger.warning("기사 항목 파싱 실패 (키워드: '%s'): %s", keyword, exc)
            continue

    recent_articles.sort(key=lambda a: a.published_at, reverse=True)
    selected = recent_articles[:max_articles]
    logger.info("키워드 '%s': 최근 %d시간 기사 %d건 수집 (최대 %d건 적용)", keyword, hours_limit, len(selected), max_articles)
    return selected


def deduplicate_articles(articles: list[Article], similarity_threshold: float = 0.65) -> list[Article]:
    """Remove exact URL duplicates and near-duplicate titles using SequenceMatcher."""
    sorted_articles = sorted(articles, key=lambda a: a.published_at, reverse=True)
    unique_articles: list[Article] = []
    seen_links: set[str] = set()
    seen_norm_titles: list[str] = []

    for article in sorted_articles:
        if article.link in seen_links:
            continue

        norm_title = _normalize_for_similarity(article.clean_title)
        if not norm_title:
            continue

        is_duplicate = False
        for existing_norm in seen_norm_titles:
            if norm_title == existing_norm:
                is_duplicate = True
                break
            if SequenceMatcher(None, norm_title, existing_norm).ratio() >= similarity_threshold:
                is_duplicate = True
                break

        if is_duplicate:
            continue

        seen_links.add(article.link)
        seen_norm_titles.append(norm_title)
        unique_articles.append(article)

    return unique_articles


def collect_all_news(config: AppConfig) -> CollectedNews:
    """Collect and deduplicate RSS articles for industry and all configured companies."""
    now_utc = datetime.now(timezone.utc)
    logger.info("뉴스 수집 시작 (기준: 최근 %d시간)", config.hours_limit)

    industry_raw: list[Article] = []
    for keyword in config.industry_keywords:
        industry_raw.extend(
            fetch_rss_for_keyword(
                keyword=keyword,
                hours_limit=config.hours_limit,
                max_articles=config.max_articles_per_keyword,
                now_utc=now_utc,
            )
        )
    industry_articles = deduplicate_articles(industry_raw)
    logger.info("물류업계 전반: 중복 제거 후 %d건", len(industry_articles))

    company_articles: dict[str, list[Article]] = {}
    for company_name, keywords in config.companies.items():
        raw_list: list[Article] = []
        for keyword in keywords:
            raw_list.extend(
                fetch_rss_for_keyword(
                    keyword=keyword,
                    hours_limit=config.hours_limit,
                    max_articles=config.max_articles_per_keyword,
                    now_utc=now_utc,
                )
            )
        deduped = deduplicate_articles(raw_list)
        company_articles[company_name] = deduped
        logger.info("기업 [%s]: 중복 제거 후 %d건", company_name, len(deduped))

    return CollectedNews(industry=industry_articles, companies=company_articles)
