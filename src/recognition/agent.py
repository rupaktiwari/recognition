from __future__ import annotations

from collections.abc import Iterator
from typing import Protocol

from recognition.models import Paper
from recognition.parse import openalex_short_id, parse_action
from recognition.rank import keywords, rank_papers

SYSTEM = """You are the search planner inside Recognition, a literature agent.
You do not know paper titles. You only choose the next catalog search.
Reply with one JSON object and no other text.

Actions:
{"action":"search_openalex","query":"short academic keywords","year_from":2019}
{"action":"search_arxiv","query":"short academic keywords"}
{"action":"related_works","paper_id":"W123"}
{"action":"references","paper_id":"W123"}
{"action":"finish"}

Rules:
- The first successful action must be search_openalex or search_arxiv.
- Each search returns up to 25 papers. One search is not the whole review.
- After a search, use different keywords, related_works, or references. Do not repeat a query.
- query is a few keywords, not the whole brief.
- paper_id must be copied from the list. Only ids that start with W can be expanded.
- Use related_works or references after a search, to catch papers the keywords missed.
- Do not repeat a search that is already listed.
- finish only when the list already has papers that match the brief.
- year_from is optional. Include it when the brief gives a start year.
"""


class Planner(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class Catalog(Protocol):
    def search_openalex(self, query: str, year_from: int | None) -> list[Paper]: ...
    def search_arxiv(self, query: str) -> list[Paper]: ...
    def related_works(self, paper_id: str) -> list[Paper]: ...
    def references(self, paper_id: str) -> list[Paper]: ...


def stricter_year(user_year: int | None, model_year: int | None) -> int | None:
    years = [year for year in (user_year, model_year) if isinstance(year, int)]
    return max(years) if years else None


class LiteratureAgent:
    def __init__(self, planner: Planner, catalog: Catalog) -> None:
        self.planner = planner
        self.catalog = catalog

    def run(
        self,
        brief: str,
        year_from: int | None = None,
        max_steps: int = 5,
    ) -> Iterator[dict[str, object]]:
        brief = brief.strip()
        corpus: dict[str, Paper] = {}
        searches: list[str] = []
        complaint = ""
        steps = max(2, min(max_steps, 8))
        useful = 0
        shown = 0
        tries = 0

        while useful < steps and tries < steps * 3:
            tries += 1
            shown += 1
            action = None
            for _attempt in range(2):
                raw = self.planner.complete(
                    SYSTEM,
                    self._prompt(brief, year_from, corpus, searches, complaint),
                )
                try:
                    action = parse_action(raw)
                    break
                except ValueError as exc:
                    complaint = str(exc)
            if action is None:
                yield {
                    "type": "step",
                    "step": shown,
                    "action": "unreadable",
                    "detail": complaint,
                    "added": 0,
                }
                continue

            outcome = self._act(action, corpus, searches, year_from)
            complaint = str(outcome["complaint"])
            yield {
                "type": "step",
                "step": shown,
                "action": action.name,
                "detail": outcome["detail"],
                "added": outcome["added"],
            }
            if outcome["stop"]:
                break
            if not complaint:
                useful += 1

        if not corpus:
            query = keywords(brief) or brief[:120]
            label = f"openalex: {query}"
            if label.casefold() not in searches:
                added = self._absorb(
                    self.catalog.search_openalex(query, year_from),
                    corpus,
                    label,
                )
                searches.append(label.casefold())
                yield {
                    "type": "step",
                    "step": steps + 1,
                    "action": "search_openalex",
                    "detail": f"{label} (keyword fallback, {added} new)",
                    "added": added,
                }

        if not corpus:
            yield {
                "type": "error",
                "message": "No papers came back from OpenAlex or arXiv for this brief.",
            }
            return

        ranked = rank_papers(list(corpus.values()), brief)
        yield {"type": "result", "papers": [paper.to_dict() for paper in ranked]}

    def _act(
        self,
        action,
        corpus: dict[str, Paper],
        searches: list[str],
        user_year: int | None,
    ) -> dict[str, object]:
        if action.name == "finish":
            if not corpus:
                return _reject("finish is not allowed until a search returns papers")
            return {"complaint": "", "detail": "stopping", "added": 0, "stop": True}

        if action.name in {"search_openalex", "search_arxiv"}:
            query = " ".join(action.query.split())
            if len(query) < 3:
                return _reject("query is empty; send a short keyword query")
            year = stricter_year(user_year, action.year_from) if action.name == "search_openalex" else None
            label = f"{'openalex' if action.name == 'search_openalex' else 'arxiv'}: {query}"
            if year:
                label = f"{label} | from {year}"
            if label.casefold() in searches:
                return _reject(f"already searched {label}")
            try:
                if action.name == "search_openalex":
                    found = self.catalog.search_openalex(query, year)
                else:
                    found = self.catalog.search_arxiv(query)
            except Exception as exc:
                return _reject(f"{action.name} failed: {exc.__class__.__name__}")
            added = self._absorb(found, corpus, label)
            searches.append(label.casefold())
            return {
                "complaint": "",
                "detail": f"{label} ({len(found)} returned, {added} new)",
                "added": added,
                "stop": False,
            }

        paper_id = openalex_short_id(action.paper_id)
        match = next((paper for paper in corpus.values() if paper.catalog_id == paper_id), None)
        if match is None:
            return _reject("unknown paper_id; copy a W id from the list")
        if not paper_id.startswith("W"):
            return _reject("only OpenAlex ids that start with W can be expanded")
        label = f"{'related' if action.name == 'related_works' else 'references'}: {paper_id}"
        if label.casefold() in searches:
            return _reject(f"already expanded {label}")
        try:
            if action.name == "related_works":
                found = self.catalog.related_works(paper_id)
            else:
                found = self.catalog.references(paper_id)
        except Exception as exc:
            return _reject(f"{action.name} failed: {exc.__class__.__name__}")
        added = self._absorb(found, corpus, label)
        searches.append(label.casefold())
        return {
            "complaint": "",
            "detail": f"{label} ({len(found)} returned, {added} new)",
            "added": added,
            "stop": False,
        }

    def _absorb(self, found: list[Paper], corpus: dict[str, Paper], via: str) -> int:
        added = 0
        for paper in found:
            paper.found_via = via
            current = corpus.get(paper.dedupe_key)
            if current is None:
                corpus[paper.dedupe_key] = paper
                added += 1
                continue
            corpus[paper.dedupe_key] = _prefer(current, paper)
        return added

    def _prompt(
        self,
        brief: str,
        year_from: int | None,
        corpus: dict[str, Paper],
        searches: list[str],
        complaint: str,
    ) -> str:
        lines = [
            f"Brief:\n{brief}",
            f"Start year the user set: {year_from if year_from else 'none'}",
        ]
        if searches:
            lines.append("Searches already run:\n" + "\n".join(f"- {item}" for item in searches))
        else:
            lines.append("Searches already run: none")
        if corpus:
            ranked = rank_papers(list(corpus.values()), brief)[:8]
            lines.append("Best papers so far (copy the id exactly):")
            for paper in ranked:
                lines.append(
                    f"- {paper.catalog_id} | {paper.publication_date} | {paper.relevance:.0f} | {paper.title[:90]}"
                )
        else:
            lines.append("Best papers so far: none")
        if complaint:
            lines.append(f"Your previous action was rejected: {complaint}")
        lines.append("Reply with one JSON action.")
        return "\n".join(lines)


def _reject(message: str) -> dict[str, object]:
    return {"complaint": message, "detail": message, "added": 0, "stop": False}


def _prefer(current: Paper, incoming: Paper) -> Paper:
    base, other = current, incoming
    if current.source != "openalex" and incoming.source == "openalex":
        incoming.found_via = current.found_via
        base, other = incoming, current
    if not base.abstract and other.abstract:
        base.abstract = other.abstract
    if base.citation_count < other.citation_count:
        base.citation_count = other.citation_count
    if not base.pdf_link and other.pdf_link:
        base.pdf_link = other.pdf_link
    if not base.published_on and other.published_on:
        base.published_on = other.published_on
    if not base.doi and other.doi:
        base.doi = other.doi
    if base.catalog_id.startswith("arxiv:") and other.catalog_id.startswith("W"):
        base.catalog_id = other.catalog_id
    return base
