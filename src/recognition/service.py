from __future__ import annotations

from collections.abc import Iterator

from recognition.agent import LiteratureAgent
from recognition.catalog import ScholarlyCatalog
from recognition.llm import get_planner
from recognition.models import Paper


def iter_search(
    brief: str,
    year_from: int | None = None,
    max_steps: int = 5,
) -> Iterator[dict[str, object]]:
    catalog = ScholarlyCatalog()
    agent = LiteratureAgent(get_planner(), catalog)
    try:
        yield from agent.run(brief, year_from=year_from, max_steps=max_steps)
    finally:
        catalog.close()


def papers_from_result(event: dict[str, object]) -> list[Paper]:
    rows = event.get("papers")
    if not isinstance(rows, list):
        return []
    papers = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        papers.append(
            Paper(
                title=str(row.get("title") or ""),
                authors=str(row.get("authors") or ""),
                publication_date=str(row.get("publication_date") or ""),
                published_on=str(row.get("published_on") or ""),
                doi=str(row.get("doi") or ""),
                paper_link=str(row.get("paper_link") or ""),
                pdf_link=str(row.get("pdf_link") or ""),
                citation_count=int(row.get("citation_count") or 0),
                source=str(row.get("source") or ""),
                found_via=str(row.get("found_via") or ""),
                abstract=str(row.get("abstract") or ""),
                catalog_id=str(row.get("catalog_id") or ""),
                relevance=float(row.get("relevance") or 0),
            )
        )
    return papers
