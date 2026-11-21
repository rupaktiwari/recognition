from __future__ import annotations

import re
from dataclasses import dataclass

_TITLE_NOISE = re.compile(r"[^a-z0-9]+")


def normalize_title(title: str) -> str:
    return _TITLE_NOISE.sub(" ", title.casefold()).strip()


@dataclass
class Paper:
    title: str
    authors: str
    publication_date: str
    published_on: str
    doi: str
    paper_link: str
    pdf_link: str
    citation_count: int
    source: str
    found_via: str
    abstract: str
    catalog_id: str
    relevance: float = 0.0

    @property
    def dedupe_key(self) -> str:
        if self.doi:
            return "doi:" + self.doi.casefold().removeprefix("https://doi.org/")
        return "title:" + normalize_title(self.title)

    def to_dict(self) -> dict[str, object]:
        return {
            "title": self.title,
            "authors": self.authors,
            "publication_date": self.publication_date,
            "published_on": self.published_on,
            "doi": self.doi,
            "paper_link": self.paper_link,
            "pdf_link": self.pdf_link,
            "citation_count": self.citation_count,
            "source": self.source,
            "found_via": self.found_via,
            "relevance": self.relevance,
            "abstract": self.abstract,
            "catalog_id": self.catalog_id,
        }


@dataclass
class Action:
    name: str
    query: str = ""
    year_from: int | None = None
    paper_id: str = ""
