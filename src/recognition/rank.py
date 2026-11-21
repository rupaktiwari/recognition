from __future__ import annotations

import math
import re

from recognition.models import Paper

_WORDS = re.compile(r"[a-z0-9][a-z0-9-]{1,}")
_STOP = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "how",
    "in",
    "into",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "their",
    "this",
    "to",
    "using",
    "with",
}


def tokenize(text: str) -> list[str]:
    return [word for word in _WORDS.findall(text.casefold()) if word not in _STOP]


def keywords(text: str, limit: int = 12) -> str:
    seen: list[str] = []
    for word in tokenize(text):
        if word not in seen:
            seen.append(word)
        if len(seen) >= limit:
            break
    return " ".join(seen)


def bm25_scores(papers: list[Paper], brief: str, k1: float = 1.5, b: float = 0.75) -> list[float]:
    """BM25 with a strictly positive IDF.

    The common `log((N-df+0.5)/(df+0.5))` form is exactly zero when a term
    appears in half the rows, which is a normal case for a short result list.
    """
    query = tokenize(brief)
    if not papers or not query:
        return [0.0] * len(papers)
    documents = []
    for paper in papers:
        documents.append(tokenize(f"{paper.title} {paper.title} {paper.abstract}") or ["empty"])
    count = len(documents)
    average = sum(len(document) for document in documents) / count
    document_frequency: dict[str, int] = {}
    for document in documents:
        for term in set(document):
            document_frequency[term] = document_frequency.get(term, 0) + 1
    scores: list[float] = []
    for document in documents:
        frequency: dict[str, int] = {}
        for term in document:
            frequency[term] = frequency.get(term, 0) + 1
        length = len(document)
        score = 0.0
        for term in query:
            seen = frequency.get(term, 0)
            if not seen:
                continue
            df = document_frequency.get(term, 0)
            idf = math.log(1 + (count - df + 0.5) / (df + 0.5))
            denominator = seen + k1 * (1 - b + b * length / average)
            score += idf * (seen * (k1 + 1)) / denominator
        scores.append(score)
    return scores


def rank_papers(papers: list[Paper], brief: str, limit: int = 30) -> list[Paper]:
    if not papers:
        return []
    raw = bm25_scores(papers, brief)
    ordered = [paper for paper, _score in sorted(zip(papers, raw), key=lambda item: item[1], reverse=True)]
    scored = sorted(zip(papers, raw), key=lambda item: item[1], reverse=True)
    positive = [paper for paper, score in scored if score > 0]
    if len(positive) >= 8:
        chosen = positive[:limit]
        chosen_scores = [score for _paper, score in scored if score > 0][:limit]
    else:
        chosen = ordered[: min(limit, 15)]
        chosen_scores = [score for _paper, score in scored[: len(chosen)]]
    if not chosen:
        return []
    low = min(chosen_scores)
    high = max(chosen_scores)
    span = high - low
    for paper, score in zip(chosen, chosen_scores):
        if span < 1e-9:
            paper.relevance = 100.0 if high > 0 else 0.0
        else:
            paper.relevance = round(100 * (score - low) / span, 1)
    return chosen
