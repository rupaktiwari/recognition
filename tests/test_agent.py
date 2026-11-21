from recognition.agent import LiteratureAgent
from recognition.models import Paper


class ScriptedPlanner:
    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def complete(self, system: str, user: str) -> str:
        self.prompts.append(user)
        return self.replies.pop(0)


class FakeCatalog:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def search_openalex(self, query: str, year_from: int | None) -> list[Paper]:
        self.calls.append(f"openalex:{query}:{year_from}")
        return [_paper("W10", "Low-light face recognition", "https://doi.org/10.1000/face")]

    def search_arxiv(self, query: str) -> list[Paper]:
        self.calls.append(f"arxiv:{query}")
        return [_paper("arxiv:1", "Low-light face recognition", "https://doi.org/10.1000/face", source="arxiv")]

    def related_works(self, paper_id: str) -> list[Paper]:
        self.calls.append(f"related:{paper_id}")
        return [_paper("W11", "Nighttime surveillance faces", "https://doi.org/10.1000/night")]

    def references(self, paper_id: str) -> list[Paper]:
        self.calls.append(f"references:{paper_id}")
        return []


def test_agent_rejects_an_early_finish_then_exports_real_rows():
    planner = ScriptedPlanner(
        [
            '{"action":"finish"}',
            '{"action":"search_openalex","query":"low light face","year_from":2018}',
            '{"action":"related_works","paper_id":"W10"}',
            '{"action":"finish"}',
        ]
    )
    catalog = FakeCatalog()
    events = list(LiteratureAgent(planner, catalog).run("face recognition in low light", year_from=2019, max_steps=4))
    assert "not allowed" in planner.prompts[1]
    assert catalog.calls[0] == "openalex:low light face:2019"
    result = events[-1]
    assert result["type"] == "result"
    titles = [row["title"] for row in result["papers"]]
    assert "Low-light face recognition" in titles
    assert "Nighttime surveillance faces" in titles


def test_agent_does_not_repeat_a_search():
    planner = ScriptedPlanner(
        [
            '{"action":"search_arxiv","query":"low light face"}',
            '{"action":"search_arxiv","query":"low light face"}',
            '{"action":"finish"}',
        ]
    )
    catalog = FakeCatalog()
    events = list(LiteratureAgent(planner, catalog).run("low light face recognition", max_steps=3))
    assert catalog.calls.count("arxiv:low light face") == 1
    assert any(event["detail"] == "already searched arxiv: low light face" for event in events)


def _paper(catalog_id: str, title: str, doi: str, source: str = "openalex") -> Paper:
    return Paper(
        title=title,
        authors="Researcher",
        publication_date="2020",
        published_on="Venue",
        doi=doi,
        paper_link="https://example.org/p",
        pdf_link="",
        citation_count=1 if source == "openalex" else 0,
        source=source,
        found_via="",
        abstract=title,
        catalog_id=catalog_id,
    )
