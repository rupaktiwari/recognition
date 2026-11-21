from fastapi.testclient import TestClient

from recognition import server
from recognition.server import app


def test_page_and_script_are_served():
    client = TestClient(app)
    page = client.get("/")
    assert page.status_code == 200
    assert 'id="brief"' in page.text
    assert 'id="search-form"' in page.text
    script = client.get("/app.js")
    assert "/api/search" in script.text
    assert "/api/files" in script.text
    assert 'id="records"' in page.text


def test_search_streams_steps_and_a_workbook(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "RUNS", tmp_path)
    monkeypatch.setattr("recognition.export.EXCEL_DIR", tmp_path / "excel-files")
    monkeypatch.setattr(server, "get_planner", lambda: type("P", (), {"ensure": lambda self: None})())

    def fake_search(brief: str, year_from: int | None = None, max_steps: int = 5):
        assert "face" in brief
        assert year_from == 2019
        yield {"type": "step", "step": 1, "action": "search_openalex", "detail": "openalex: face", "added": 1}
        yield {
            "type": "result",
            "papers": [
                {
                    "title": "Low-light faces",
                    "authors": "A",
                    "publication_date": "2020",
                    "published_on": "Venue",
                    "doi": "https://doi.org/10.1000/x",
                    "paper_link": "https://example.org/p",
                    "pdf_link": "",
                    "citation_count": 4,
                    "source": "openalex",
                    "found_via": "openalex: face",
                    "relevance": 100.0,
                    "abstract": "hidden from the table payload",
                    "catalog_id": "W1",
                }
            ],
        }

    monkeypatch.setattr(server, "iter_search", fake_search)
    client = TestClient(app)
    response = client.post(
        "/api/search",
        json={"brief": "face recognition in the dark", "year_from": 2019, "max_steps": 4},
    )
    assert response.status_code == 200
    lines = [line for line in response.text.splitlines() if line.strip()]
    assert any('"action": "search_openalex"' in line for line in lines)
    assert "hidden from the table payload" not in response.text
    download = [line for line in lines if '"download"' in line][-1]
    assert "/api/files/" in download
    name = download.split("/api/files/")[1].split('"')[0]
    workbook = client.get(f"/api/files/{name}")
    assert workbook.status_code == 200
    assert workbook.content[:2] == b"PK"
    listed = client.get("/api/files")
    assert listed.status_code == 200
    assert any(item["file"] == name and "face recognition" in item["brief"] for item in listed.json())
    opened = client.get(f"/api/files/{name}/rows")
    assert opened.json()["papers"][0]["title"] == "Low-light faces"
    removed = client.delete(f"/api/files/{name}")
    assert removed.status_code == 200
    assert client.get(f"/api/files/{name}").status_code == 404
    assert client.delete("/api/files/..%2F.gitignore").status_code == 404


def test_second_search_is_refused_while_one_is_running():
    client = TestClient(app)
    assert server.RUN_LOCK.acquire(blocking=False)
    try:
        response = client.post("/api/search", json={"brief": "face recognition in the dark"})
        assert response.status_code == 409
    finally:
        server.RUN_LOCK.release()
