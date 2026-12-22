"""Static HTML dashboard and archive generator for GitHub Pages."""

from __future__ import annotations

from datetime import datetime
import json
import logging
from pathlib import Path
import re

from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.config import KST
from src.summarizer import BriefSection

logger = logging.getLogger(__name__)

DATE_FILE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}\.html$")


def _collect_archive_dates(archive_dir: Path, current_date: str) -> list[str]:
    """Scan docs/archive/*.html and return sorted unique dates (newest first)."""
    dates: set[str] = {current_date}
    if archive_dir.exists():
        for path in archive_dir.iterdir():
            if path.is_file() and DATE_FILE_PATTERN.match(path.name):
                dates.add(path.stem)
    return sorted(dates, reverse=True)


def generate_dashboard(
    sections: list[BriefSection],
    generated_at: datetime | None = None,
    templates_dir: str | Path = "templates",
    docs_dir: str | Path = "docs",
) -> tuple[Path, Path, Path]:
    """Render docs/index.html, docs/archive/YYYY-MM-DD.html, and docs/archive/dates.json."""
    now_kst = (generated_at or datetime.now(KST)).astimezone(KST)
    date_str = now_kst.strftime("%Y-%m-%d")
    updated_str = now_kst.strftime("%Y년 %m월 %d일 %H:%M KST")

    docs_path = Path(docs_dir)
    archive_path = docs_path / "archive"
    archive_path.mkdir(parents=True, exist_ok=True)

    # Ensure GitHub Pages serves static HTML/JSON without Jekyll processing
    nojekyll_path = docs_path / ".nojekyll"
    if not nojekyll_path.exists():
        nojekyll_path.write_text("", encoding="utf-8")

    archive_dates = _collect_archive_dates(archive_path, date_str)
    dates_json_path = archive_path / "dates.json"
    dates_json_path.write_text(
        json.dumps(
            {
                "latest": archive_dates[0] if archive_dates else date_str,
                "dates": archive_dates,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    env = Environment(
        loader=FileSystemLoader(str(templates_dir)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("dashboard.html")

    total_articles = sum(len(section.items) for section in sections)
    common_context = {
        "sections": sections,
        "date_str": date_str,
        "updated_str": updated_str,
        "archive_dates": archive_dates,
        "total_articles": total_articles,
    }

    # 1. Generate main page: docs/index.html
    index_path = docs_path / "index.html"
    index_html = template.render(**common_context, is_archive=False, base_path="")
    index_path.write_text(index_html, encoding="utf-8")

    # 2. Generate dated archive page: docs/archive/YYYY-MM-DD.html
    archive_file_path = archive_path / f"{date_str}.html"
    archive_html = template.render(**common_context, is_archive=True, base_path="../")
    archive_file_path.write_text(archive_html, encoding="utf-8")

    logger.info("대시보드 생성 완료: %s, %s (아카이브 총 %d일)", index_path, archive_file_path, len(archive_dates))
    return index_path, archive_file_path, dates_json_path
