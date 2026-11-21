from __future__ import annotations

import json
import re

from recognition.models import Action

_ACTIONS = {
    "search_openalex",
    "search_arxiv",
    "related_works",
    "references",
    "finish",
}


def parse_action(text: str) -> Action:
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("the model did not return a JSON object")
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ValueError("the model returned invalid JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("the model returned JSON that is not an object")
    name = str(data.get("action", "")).strip()
    if name not in _ACTIONS:
        raise ValueError(f"unknown action {name!r}")
    year = data.get("year_from")
    year_from: int | None
    if year in (None, ""):
        year_from = None
    else:
        try:
            year_from = int(year)
        except (TypeError, ValueError) as exc:
            raise ValueError("year_from must be a number") from exc
    return Action(
        name=name,
        query=str(data.get("query") or "").strip(),
        year_from=year_from,
        paper_id=str(data.get("paper_id") or "").strip(),
    )


def openalex_short_id(value: str) -> str:
    text = value.strip().rstrip("/")
    match = re.search(r"(W\d+)$", text)
    return match.group(1) if match else text
