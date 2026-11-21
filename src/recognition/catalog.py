from __future__ import annotations

import os
import time
import xml.etree.ElementTree as ET
from typing import Any

import httpx

from recognition.models import Paper
from recognition.parse import openalex_short_id

OPENALEX = "https://api.openalex.org/works"
ARXIV = "https://export.arxiv.org/api/query"
ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV_NS = "{http://arxiv.org/schemas/atom}"
SELECT = ",".join(
    [
        "id",
        "display_name",
        "authorships",
        "publication_year",
        "primary_location",
        "doi",
        "cited_by_count",
        "open_access",
        "best_oa_location",
        "abstract_inverted_index",
    ]
)


def reconstruct_abstract(inverted: dict[str, list[int]] | None) -> str:
    if not inverted:
        return ""
    placed: list[tuple[int, str]] = []
    for word, positions in inverted.items():
        for position in positions:
            placed.append((int(position), word))
    placed.sort(key=lambda item: item[0])
    return " ".join(word for _position, word in placed)


def _authors(names: list[str], limit: int = 8) -> str:
    clean = [name.strip() for name in names if name and name.strip()]
    if len(clean) <= limit:
        return "; ".join(clean)
    return "; ".join(clean[:limit]) + "; et al."


def _pdf_url(work: dict[str, Any]) -> str:
    primary = work.get("primary_location") or {}
    best = work.get("best_oa_location") or {}
    for candidate in (primary.get("pdf_url"), best.get("pdf_url")):
        if candidate:
            return str(candidate)
    oa = (work.get("open_access") or {}).get("oa_url") or ""
    if isinstance(oa, str) and ("/pdf" in oa or oa.lower().endswith(".pdf")):
        return oa
    return ""


def paper_from_openalex(work: dict[str, Any], found_via: str) -> Paper | None:
    title = str(work.get("display_name") or "").strip()
    if not title:
        return None
    names = []
    for authorship in work.get("authorships") or []:
        author = authorship.get("author") or {}
        names.append(str(author.get("display_name") or ""))
    location = work.get("primary_location") or {}
    source = location.get("source") or {}
    venue = str(source.get("display_name") or location.get("raw_source_name") or "")
    doi = str(work.get("doi") or "")
    landing = str(location.get("landing_page_url") or doi or work.get("id") or "")
    year = work.get("publication_year")
    return Paper(
        title=title,
        authors=_authors(names),
        publication_date=str(year or ""),
        published_on=venue,
        doi=doi,
        paper_link=landing,
        pdf_link=_pdf_url(work),
        citation_count=int(work.get("cited_by_count") or 0),
        source="openalex",
        found_via=found_via,
        abstract=reconstruct_abstract(work.get("abstract_inverted_index")),
        catalog_id=openalex_short_id(str(work.get("id") or "")),
    )


def paper_from_arxiv(entry: ET.Element, found_via: str) -> Paper | None:
    def text(tag: str) -> str:
        node = entry.find(f"{ATOM}{tag}")
        return " ".join((node.text or "").split()) if node is not None and node.text else ""

    title = text("title")
    if not title:
        return None
    authors = _authors([node.text or "" for node in entry.findall(f"{ATOM}author/{ATOM}name")])
    published = text("published")[:10]
    abstract = text("summary")
    abs_url = text("id")
    pdf_url = ""
    for link in entry.findall(f"{ATOM}link"):
        if link.attrib.get("title") == "pdf" or link.attrib.get("type") == "application/pdf":
            pdf_url = link.attrib.get("href", "")
            break
    doi_node = entry.find(f"{ARXIV_NS}doi")
    doi = f"https://doi.org/{doi_node.text.strip()}" if doi_node is not None and doi_node.text else ""
    category = entry.find(f"{ARXIV_NS}primary_category")
    term = category.attrib.get("term", "") if category is not None else ""
    short = abs_url.rstrip("/").split("/")[-1] if abs_url else title
    return Paper(
        title=title,
        authors=authors,
        publication_date=published,
        published_on=f"arXiv ({term})" if term else "arXiv",
        doi=doi,
        paper_link=abs_url,
        pdf_link=pdf_url,
        citation_count=0,
        source="arxiv",
        found_via=found_via,
        abstract=abstract,
        catalog_id=f"arxiv:{short}",
    )


class ScholarlyCatalog:
    def __init__(self, mailto: str | None = None, page_size: int = 25) -> None:
        self.mailto = mailto or os.environ.get("RECOGNITION_MAILTO", "recognition@example.com")
        self.page_size = page_size
        self._arxiv_not_before = 0.0
        self._http = httpx.Client(
            timeout=httpx.Timeout(60.0, connect=15.0),
            follow_redirects=True,
            headers={"User-Agent": f"Recognition/0.1 (mailto:{self.mailto})"},
        )

    def close(self) -> None:
        self._http.close()

    def search_openalex(self, query: str, year_from: int | None) -> list[Paper]:
        params: dict[str, str | int] = {
            "search": query,
            "per-page": self.page_size,
            "mailto": self.mailto,
            "select": SELECT,
        }
        if year_from:
            params["filter"] = f"publication_year:>{year_from - 1}"
        payload = self._get_json(OPENALEX, params)
        via = f"openalex: {query}"
        return self._works(payload, via)

    def search_arxiv(self, query: str) -> list[Paper]:
        terms = [part for part in query.replace('"', " ").split() if part][:8]
        if not terms:
            return []
        search_query = "+AND+".join(f"all:{term}" for term in terms)
        self._wait_for_arxiv()
        response = self._request(
            "GET",
            ARXIV,
            params={"search_query": search_query, "start": 0, "max_results": self.page_size},
        )
        response.raise_for_status()
        root = ET.fromstring(response.text)
        via = f"arxiv: {query}"
        papers = []
        for entry in root.findall(f"{ATOM}entry"):
            paper = paper_from_arxiv(entry, via)
            if paper:
                papers.append(paper)
        return papers

    def related_works(self, paper_id: str) -> list[Paper]:
        return self._expand(paper_id, "related_works")

    def references(self, paper_id: str) -> list[Paper]:
        return self._expand(paper_id, "referenced_works")

    def _expand(self, paper_id: str, field: str) -> list[Paper]:
        short = openalex_short_id(paper_id)
        if not short.startswith("W"):
            raise ValueError("related works and references need an OpenAlex id such as W123")
        payload = self._get_json(
            f"{OPENALEX}/{short}",
            {"mailto": self.mailto, "select": field},
        )
        ids = [openalex_short_id(str(item)) for item in payload.get(field) or []]
        ids = [item for item in ids if item.startswith("W")][: self.page_size]
        if not ids:
            return []
        listed = self._get_json(
            OPENALEX,
            {
                "filter": "openalex:" + "|".join(ids),
                "per-page": len(ids),
                "mailto": self.mailto,
                "select": SELECT,
            },
        )
        label = "related" if field == "related_works" else "references"
        return self._works(listed, f"{label}: {short}")

    def _works(self, payload: dict[str, Any], via: str) -> list[Paper]:
        papers = []
        for work in payload.get("results") or []:
            paper = paper_from_openalex(work, via)
            if paper:
                papers.append(paper)
        return papers

    def _get_json(self, url: str, params: dict[str, str | int]) -> dict[str, Any]:
        response = self._request("GET", url, params=params)
        if response.status_code in {429, 503}:
            time.sleep(1.5)
            response = self._request("GET", url, params=params)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise RuntimeError(f"unexpected response from {url}")
        return data

    def _request(self, method: str, url: str, params: dict[str, str | int] | None = None) -> httpx.Response:
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                response = self._http.request(method, url, params=params)
            except httpx.TimeoutException as exc:
                last_error = exc
                time.sleep(1.0)
                continue
            if response.status_code == 429:
                time.sleep(3 * (attempt + 1))
                last_error = httpx.HTTPStatusError(
                    "catalog rate limit",
                    request=response.request,
                    response=response,
                )
                continue
            return response
        assert last_error is not None
        raise last_error

    def _wait_for_arxiv(self) -> None:
        delay = self._arxiv_not_before - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        self._arxiv_not_before = time.monotonic() + 3.0
