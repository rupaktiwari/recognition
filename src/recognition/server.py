from __future__ import annotations

import json
import threading
import uuid
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator

from recognition.export import excel_file, to_xlsx
from recognition.history import delete_record, list_records, read_record, remember, workbook_path
from recognition.llm import get_planner
from recognition.service import iter_search, papers_from_result

WEB = Path(__file__).resolve().parents[2] / "web"
RUNS = Path(__file__).resolve().parents[2] / "runs"
RUN_LOCK = threading.Lock()

app = FastAPI(title="Recognition", docs_url=None, redoc_url=None)


class SearchRequest(BaseModel):
    brief: str
    year_from: int | None = None
    max_steps: int = 5

    @field_validator("brief")
    @classmethod
    def brief_has_text(cls, value: str) -> str:
        text = value.strip()
        if len(text) < 8:
            raise ValueError("Describe the research in a sentence or two.")
        return text

    @field_validator("year_from")
    @classmethod
    def year_in_range(cls, value: int | None) -> int | None:
        if value is None:
            return None
        if value < 1950 or value > 2030:
            raise ValueError("year_from must be between 1950 and 2030")
        return value

    @field_validator("max_steps")
    @classmethod
    def cap_steps(cls, value: int) -> int:
        return min(max(value, 2), 8)


class Health(BaseModel):
    status: str = Field(default="ok")


@app.get("/api/health")
def health() -> Health:
    return Health()


@app.post("/api/search")
def search(body: SearchRequest) -> StreamingResponse:
    if not RUN_LOCK.acquire(blocking=False):
        return JSONResponse(
            {"error": "A search is already running. Wait for it to finish."},
            status_code=409,
        )

    def events():
        try:
            yield _line({"type": "status", "message": "Loading the local model. The first run downloads about 1 GB."})
            try:
                get_planner().ensure()
            except Exception as exc:
                yield _line({"type": "error", "message": f"Could not load the local model: {exc}"})
                return
            yield _line({"type": "status", "message": "Model ready. Choosing a search."})
            try:
                for event in iter_search(body.brief, year_from=body.year_from, max_steps=body.max_steps):
                    if event.get("type") != "result":
                        yield _line(event)
                        continue
                    papers = papers_from_result(event)
                    run_id = uuid.uuid4().hex
                    workbook = to_xlsx(papers)
                    RUNS.mkdir(parents=True, exist_ok=True)
                    (RUNS / f"{run_id}.xlsx").write_bytes(workbook)
                    saved = excel_file(body.brief)
                    saved.write_bytes(workbook)
                    remember(saved, body.brief, body.year_from, body.max_steps)
                    rows = event["papers"]
                    if not isinstance(rows, list):
                        rows = []
                    public = [
                        {key: row[key] for key in row if key != "abstract"}
                        for row in rows
                        if isinstance(row, dict)
                    ]
                    yield _line(
                        {
                            "type": "result",
                            "papers": public,
                            "count": len(public),
                            "download": f"/api/files/{saved.name}",
                            "saved": saved.name,
                        }
                    )
            except Exception as exc:
                yield _line({"type": "error", "message": f"Search failed: {exc}"})
        finally:
            RUN_LOCK.release()

    return StreamingResponse(events(), media_type="application/x-ndjson")


@app.get("/api/files")
def files() -> list[dict[str, object]]:
    return list_records()


@app.get("/api/files/{name}")
def file_detail(name: str) -> FileResponse:
    try:
        path = workbook_path(name)
    except ValueError:
        return JSONResponse({"error": "Unknown file."}, status_code=404)
    if not path.is_file():
        return JSONResponse({"error": "That workbook is gone."}, status_code=404)
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=path.name,
    )


@app.get("/api/files/{name}/rows")
def file_rows(name: str) -> JSONResponse:
    try:
        return JSONResponse(read_record(name))
    except ValueError:
        return JSONResponse({"error": "Unknown file."}, status_code=404)
    except FileNotFoundError:
        return JSONResponse({"error": "That workbook is gone."}, status_code=404)


@app.delete("/api/files/{name}")
def remove_file(name: str) -> JSONResponse:
    try:
        path = workbook_path(name)
    except ValueError:
        return JSONResponse({"error": "Unknown file."}, status_code=404)
    if not path.is_file():
        return JSONResponse({"error": "That workbook is gone."}, status_code=404)
    delete_record(name)
    return JSONResponse({"deleted": name})


@app.get("/api/download/{run_id}")
def download(run_id: str) -> FileResponse:
    if len(run_id) != 32 or any(char not in "0123456789abcdef" for char in run_id):
        return JSONResponse({"error": "Unknown file."}, status_code=404)
    path = RUNS / f"{run_id}.xlsx"
    if not path.is_file():
        return JSONResponse({"error": "That workbook is gone."}, status_code=404)
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename="recognition-papers.xlsx",
    )


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/styles.css")
def styles() -> FileResponse:
    return FileResponse(WEB / "styles.css", media_type="text/css", headers={"Cache-Control": "no-cache"})


@app.get("/app.js")
def script() -> FileResponse:
    return FileResponse(WEB / "app.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


def _line(payload: dict[str, object]) -> str:
    return json.dumps(payload) + "\n"


def main() -> None:
    uvicorn.run("recognition.server:app", host="127.0.0.1", port=8000, reload=False)
