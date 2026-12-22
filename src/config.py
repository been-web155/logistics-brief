"""Configuration loader for config.yaml."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta, timezone
from pathlib import Path
import yaml

KST = timezone(timedelta(hours=9))


@dataclass(frozen=True)
class AppConfig:
    companies: dict[str, list[str]]
    industry_keywords: list[str]
    hours_limit: int = 24
    max_articles_per_keyword: int = 5


def load_config(config_path: str | Path = "config.yaml") -> AppConfig:
    """Load and validate application settings from config.yaml."""
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"설정 파일을 찾을 수 없습니다: {path}")

    with path.open("r", encoding="utf-8") as file:
        raw = yaml.safe_load(file) or {}

    companies_raw = raw.get("companies", {})
    if not isinstance(companies_raw, dict):
        raise ValueError("config.yaml의 'companies' 항목은 딕셔너리 형태여야 합니다.")

    companies: dict[str, list[str]] = {}
    for company_name, keywords in companies_raw.items():
        if isinstance(keywords, list):
            companies[str(company_name)] = [str(k).strip() for k in keywords if str(k).strip()]
        else:
            companies[str(company_name)] = []

    industry_raw = raw.get("industry_keywords", [])
    industry_keywords = [str(k).strip() for k in industry_raw if str(k).strip()] if isinstance(industry_raw, list) else []

    hours_limit = int(raw.get("hours_limit", 24))
    max_articles_per_keyword = int(raw.get("max_articles_per_keyword", 5))

    return AppConfig(
        companies=companies,
        industry_keywords=industry_keywords,
        hours_limit=hours_limit,
        max_articles_per_keyword=max_articles_per_keyword,
    )
