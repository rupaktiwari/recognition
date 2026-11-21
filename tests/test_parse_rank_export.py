from openpyxl import load_workbook

from recognition.agent import stricter_year
from recognition.llm import ram_is_safe
from recognition.catalog import reconstruct_abstract
from recognition.export import COLUMNS, to_xlsx
from recognition.models import Paper
from recognition.parse import parse_action
from recognition.rank import keywords, rank_papers


def test_reconstruct_abstract_uses_positions():
    text = reconstruct_abstract({"world": [1], "hello": [0]})
    assert text == "hello world"


def test_parse_action_accepts_fenced_json():
    action = parse_action('Sure\n```json\n{"action":"search_openalex","query":"low light","year_from":2019}\n```')
    assert action.name == "search_openalex"
    assert action.query == "low light"
    assert action.year_from == 2019


def test_parse_action_rejects_unknown_action():
    try:
        parse_action('{"action":"browse_web"}')
    except ValueError as exc:
        assert "unknown" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_keywords_drop_stopwords():
    assert "face" in keywords("the face recognition in the dark")
    assert "the" not in keywords("the face recognition in the dark").split()


def test_model_stays_unloaded_when_swap_is_already_full():
    assert ram_is_safe(2300, 800) is False
    assert ram_is_safe(3100, 1000) is False
    assert ram_is_safe(3600, 500) is True
    assert ram_is_safe(2800, 1800) is True


def test_stricter_year_keeps_the_later_bound():
    assert stricter_year(2019, 2010) == 2019
    assert stricter_year(None, None) is None


def test_rank_puts_the_matching_paper_first():
    dim = _paper("Dim indoor face recognition", "A method for face recognition in dark rooms.")
    other = _paper("Plant leaf classification", "Leaves and crops.")
    ranked = rank_papers([other, dim], "indoor face recognition in dark rooms")
    assert ranked[0].title.startswith("Dim")
    assert ranked[0].relevance == 100.0


def test_workbook_has_the_audit_columns(tmp_path):
    path = tmp_path / "papers.xlsx"
    path.write_bytes(to_xlsx([_paper("Dim light faces", "Abstract", doi="https://doi.org/10.1000/example")]))
    sheet = load_workbook(path).active
    headers = [cell.value for cell in sheet[1]]
    assert headers == [label for _key, label, _width in COLUMNS]
    assert sheet["A2"].value == "Dim light faces"
    assert sheet["F2"].hyperlink.target == "https://doi.org/10.1000/example"


def _paper(title: str, abstract: str, doi: str = "") -> Paper:
    return Paper(
        title=title,
        authors="Ada Lovelace",
        publication_date="2021",
        published_on="Example Venue",
        doi=doi,
        paper_link=doi or "https://example.org/paper",
        pdf_link="",
        citation_count=3,
        source="openalex",
        found_via="openalex: test",
        abstract=abstract,
        catalog_id="W1",
    )
