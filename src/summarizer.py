"""Gemini API summarizer using google-genai SDK (gemini-2.5-flash)."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import os
import time

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from src.collector import Article, CollectedNews

logger = logging.getLogger(__name__)

MODEL_NAME = "gemini-2.5-flash"
MAX_ITEMS_PER_SECTION = 5
NO_NEWS_MESSAGE = "최근 24시간 내 주요 소식 없음"


class _LLMSummaryItem(BaseModel):
    article_id: int = Field(description="입력된 기사 목록의 정수 ID")
    title: str = Field(description="기사의 핵심 내용을 담은 간결한 한국어 제목")
    bullets: list[str] = Field(
        description="제공된 기사 제목과 요약문만 근거로 작성한 핵심 3줄 요약 (정확히 3개의 문장)"
    )


class _LLMSectionResponse(BaseModel):
    items: list[_LLMSummaryItem] = Field(
        description="중요도와 최신성을 기준으로 선별한 기사 요약 목록"
    )


@dataclass
class BriefItem:
    title: str
    bullets: list[str]
    link: str
    source: str
    published_str: str


@dataclass
class BriefSection:
    id: str
    title: str
    badge: str
    items: list[BriefItem]
    empty_message: str = NO_NEWS_MESSAGE


def _format_articles_for_prompt(articles: list[Article]) -> str:
    lines: list[str] = []
    for idx, article in enumerate(articles, start=1):
        snippet = article.summary if article.summary else "(추가 요약문 없음)"
        lines.append(
            f"[ID: {idx}]\n"
            f"- 제목: {article.clean_title}\n"
            f"- 언론사: {article.source}\n"
            f"- 발행시각: {article.published_str}\n"
            f"- RSS 요약문: {snippet}\n"
        )
    return "\n".join(lines)


def _build_prompt(section_title: str, focus_instruction: str, articles: list[Article], max_items: int) -> str:
    articles_block = _format_articles_for_prompt(articles)
    return f"""당신은 한국 물류·유통 산업 전문 리서치 애널리스트입니다.
아래는 구글 뉴스 RSS에서 수집한 최근 24시간 기사 목록(제목과 짧은 RSS 요약문만 포함)입니다.

[섹션]: {section_title}
[선별 기준]: {focus_instruction}
[최대 선별 건수]: 최대 {max_items}건 (중요도와 최신순을 종합 고려, 관련성이 낮거나 중복되는 주제는 제외)

[엄격한 사실 기반 작성 규칙]
1. 구글 뉴스 RSS는 전체 본문이 아니라 제목과 짧은 요약문만 제공합니다.
2. 제공된 텍스트에 명시되지 않은 수치, 기업 실적, 관계자 발언, 배경, 전망 등을 절대 지어내거나 추측하지 마세요.
3. 각 기사마다 제공된 정보 범위 안에서만 사실적으로 핵심 3줄 요약(`bullets` 배열, 정확히 3문장)을 한국어로 작성하세요.
4. 제공된 텍스트가 짧은 경우에도 없는 사실을 보태지 말고, 텍스트에 나타난 ① 핵심 사건/발표, ② 관련 주체·대상, ③ 언급된 맥락·키워드를 중심으로 간결하게 3문장으로 나누어 정리하세요.
5. `article_id`는 반드시 아래 입력 목록에 있는 정수 ID를 그대로 반환하세요.
6. 섹션 주제와 직접 관련이 없는 기사는 선별하지 마세요. 관련 기사가 전혀 없으면 빈 배열(`items: []`)을 반환하세요.

[수집된 기사 목록]
{articles_block}
"""


def _fallback_items(articles: list[Article], max_items: int) -> list[BriefItem]:
    """Graceful fallback if Gemini API fails: show top recent RSS items without hallucination."""
    fallback: list[BriefItem] = []
    for article in articles[:max_items]:
        bullets = [
            f"기사 제목: {article.clean_title}",
            f"출처 및 발행시각: {article.source} ({article.published_str})",
            "AI 요약 호출 중 일시적 오류가 발생해 원문 링크를 대신 제공합니다.",
        ]
        fallback.append(
            BriefItem(
                title=article.clean_title,
                bullets=bullets,
                link=article.link,
                source=article.source,
                published_str=article.published_str,
            )
        )
    return fallback


def _summarize_section(
    client: genai.Client,
    section_title: str,
    focus_instruction: str,
    articles: list[Article],
    max_items: int = MAX_ITEMS_PER_SECTION,
) -> list[BriefItem]:
    """Summarize a single section using Gemini 2.5 Flash with structured JSON output."""
    if not articles:
        logger.info("[%s] 수집된 기사가 없어 요약을 건너뜁니다.", section_title)
        return []

    # Cap input candidates to keep prompt focused and within token budget
    candidates = articles[:25]
    prompt = _build_prompt(section_title, focus_instruction, candidates, max_items)

    last_error: Exception | None = None
    for attempt in range(1, 3):
        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=_LLMSectionResponse,
                    temperature=0.2,
                ),
            )
            parsed = _LLMSectionResponse.model_validate_json(response.text)
            items: list[BriefItem] = []
            used_ids: set[int] = set()

            for item in parsed.items:
                if item.article_id in used_ids:
                    continue
                if not (1 <= item.article_id <= len(candidates)):
                    continue
                used_ids.add(item.article_id)
                source_article = candidates[item.article_id - 1]
                clean_bullets = [b.strip() for b in item.bullets if b and b.strip()][:3]
                if not clean_bullets:
                    clean_bullets = [source_article.clean_title]

                items.append(
                    BriefItem(
                        title=item.title.strip() or source_article.clean_title,
                        bullets=clean_bullets,
                        link=source_article.link,
                        source=source_article.source,
                        published_str=source_article.published_str,
                    )
                )
                if len(items) >= max_items:
                    break

            logger.info("[%s] AI 요약 완료 (%d건)", section_title, len(items))
            return items
        except Exception as exc:
            last_error = exc
            logger.warning("[%s] Gemini API 호출 실패 (시도 %d/2): %s", section_title, attempt, exc)
            if attempt < 2:
                time.sleep(2)

    logger.error("[%s] AI 요약 최종 실패로 기본 기사 목록으로 대체합니다: %s", section_title, last_error)
    return _fallback_items(candidates, max_items)


def summarize_all_sections(collected: CollectedNews, api_key: str | None = None) -> list[BriefSection]:
    """Generate all 4 required dashboard sections using Gemini 2.5 Flash."""
    resolved_key = api_key or os.getenv("GEMINI_API_KEY", "").strip()
    if not resolved_key:
        raise ValueError(
            "GEMINI_API_KEY 환경변수가 설정되지 않았습니다. "
            ".env 파일 또는 GitHub Secrets에 GEMINI_API_KEY를 설정해 주세요."
        )

    client = genai.Client(api_key=resolved_key)
    sections: list[BriefSection] = []

    # 1) 오늘의 물류업계 핵심 이슈 (최대 5건)
    industry_items = _summarize_section(
        client=client,
        section_title="오늘의 물류업계 핵심 이슈",
        focus_instruction="국내 물류센터, 스마트물류, 풀필먼트, 콜드체인, 택배업계, 공급망(SCM), 물류 자동화 분야의 가장 중요한 핵심 이슈를 선별하세요.",
        articles=collected.industry,
        max_items=MAX_ITEMS_PER_SECTION,
    )
    sections.append(
        BriefSection(
            id="industry",
            title="오늘의 물류업계 핵심 이슈",
            badge="INDUSTRY",
            items=industry_items,
            empty_message="최근 24시간 내 물류업계 주요 소식 없음",
        )
    )

    # 2~4) 관심 기업별 주요 동향 (기업당 최대 5건)
    for idx, (company_name, articles) in enumerate(collected.companies.items(), start=1):
        company_items = _summarize_section(
            client=client,
            section_title=f"{company_name} 주요 동향",
            focus_instruction=f"{company_name} 및 관련 물류 사업과 직접 연관된 최신 주요 동향 기사를 중요도·최신순으로 선별하세요.",
            articles=articles,
            max_items=MAX_ITEMS_PER_SECTION,
        )
        sections.append(
            BriefSection(
                id=f"company-{idx}",
                title=f"{company_name} 주요 동향",
                badge="COMPANY",
                items=company_items,
                empty_message=NO_NEWS_MESSAGE,
            )
        )

    return sections
