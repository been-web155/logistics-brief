"""Main entry point for Daily Logistics Brief."""

from __future__ import annotations

from datetime import datetime
import logging
import sys

from dotenv import load_dotenv

from src.collector import collect_all_news
from src.config import KST, load_config
from src.generator import generate_dashboard
from src.summarizer import summarize_all_sections


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


def main() -> int:
    setup_logging()
    logger = logging.getLogger("main")

    load_dotenv()

    try:
        config = load_config("config.yaml")
        collected = collect_all_news(config)
        sections = summarize_all_sections(collected)
        now_kst = datetime.now(KST)
        generate_dashboard(sections=sections, generated_at=now_kst)
        logger.info("데일리 물류 브리핑 생성이 정상 완료되었습니다.")
        return 0
    except Exception as exc:
        logger.exception("실행 중 치명적 오류가 발생했습니다: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
