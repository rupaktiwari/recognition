# Recognition

A local literature agent for researchers. You write a short brief about the work you are doing. The agent decides which catalog searches to run, keeps only papers those catalogs actually return, and hands you an Excel file you can audit.

This is a portfolio project in agentic engineering. The model is a planner. It does not browse the open web, and it is not allowed to invent papers.

## What you do

You give Recognition a few lines of context:

> Indoor face recognition for cameras in poor lighting. I care about methods that still work at night or in dim rooms, from 2019 onward. Skip ID-card photo matching.

You can type that in the browser, or pass the same text to the terminal.

## What you get

An `.xlsx` file with one row per paper:

| Column | Meaning |
| --- | --- |
| title | Paper title |
| authors | Author list |
| publication_date | Year, or a full date when the catalog has one |
| published_on | Journal, conference, or archive |
| doi | DOI when the catalog provides one |
| paper_link | Page where you can open the paper |
| pdf_link | Direct PDF when an open-access file exists |
| citation_count | Citations counted by OpenAlex. `0` when the row came only from arXiv |
| source | `openalex` or `arxiv` |
| found_via | The search or expansion step that surfaced the paper |
| relevance | 0–100, relative to the other rows in this run |
| abstract | Abstract text, so you can judge the row before opening it |

The page shows the same rows and a button that downloads the workbook. The workbook is the deliverable. You open the links and decide what belongs in the review.

## Why this is an agent

A fixed script would turn the brief into one query, call one API, and stop. Recognition does not do that.

A small local model sits in a loop. Each turn it sees the brief, the searches already tried, and the best titles found so far. It then chooses one action:

- `search_openalex` — search the OpenAlex catalog
- `search_arxiv` — search arXiv
- `related_works` — papers OpenAlex lists as related to one result
- `references` — papers cited by one result
- `finish` — stop and build the spreadsheet

Python runs the action, stores the records, and shows the model the new titles. The loop repeats until the model finishes or it hits a cap (default 5 steps, hard maximum 8).

That loop is the agent. The catalogs, the ranker, and the spreadsheet are the tools around it.

```mermaid
flowchart TB
  brief[Research brief]
  page[Browser page: HTML CSS JS]
  cli[Terminal command]
  api[Python server]
  agent[Agent loop]
  model[Local model: Qwen2.5 1.5B Instruct]
  openalex[OpenAlex API]
  arxiv[arXiv API]
  rank[BM25 ranker]
  sheet[Excel workbook]

  brief --> page
  brief --> cli
  page --> api
  cli --> agent
  api --> agent
  agent --> model
  model --> agent
  agent --> openalex
  agent --> arxiv
  openalex --> agent
  arxiv --> agent
  agent --> rank
  rank --> sheet
  sheet --> page
  sheet --> cli
```

One run, in order:

```mermaid
sequenceDiagram
  participant Page
  participant Server
  participant Model
  participant Catalogs

  Page->>Server: brief, optional start year, step cap
  Server->>Page: loading the local model
  loop Until finish or the step cap
    Server->>Model: brief, past searches, best titles
    Model->>Server: one JSON action
    Server->>Catalogs: run that action
    Catalogs->>Server: paper records
    Server->>Page: what was searched and how many new papers
  end
  Server->>Server: rank, write xlsx
  Server->>Page: table and download link
```

## Pieces

### Page

`web/index.html`, `web/styles.css`, and `web/app.js`. No React, no build step, no frontend framework. The page posts the brief to the Python server, reads a stream of step updates, draws the table, and links to the workbook.

### Server

A small FastAPI app. It serves those three files and two endpoints:

- `POST /api/search` streams newline-delimited JSON events as the agent works
- `GET /api/download/{id}` returns the workbook for that run

The same agent is available without the browser:

```bash
uv run recognition "your brief" --year-from 2019 -o papers.xlsx
```

### Planner

`Qwen2.5-1.5B-Instruct` in GGUF, Q4_K_M, through `llama-cpp-python`. It runs on CPU. This machine has 8 GB of RAM and no NVIDIA GPU, so a 7B model is the wrong default. The 1.5B model only chooses the next action. It writes a short JSON object, at most 120 tokens, a handful of times per run.

Before the weights are mapped, the process reads `/proc/meminfo`. It loads when at least 2.4 GB is still available, which covers the 1.1 GB file plus room for the page and the OS. Otherwise it stops with an error and leaves the model on disk. Generation uses 2 threads, a 1024-token context, and memory mapping without locking pages into RAM. One search at a time.

The weights download once, about 1 GB, into the Hugging Face cache.

### Catalogs

OpenAlex is the main catalog. It covers most fields and returns title, authors, year, venue, DOI, abstract, citation count, open-access links, related works, and references. No key. Requests send a contact address so they stay in the polite pool.

arXiv covers preprints in computing, math, physics, and nearby fields. The client waits between arXiv calls. Citation counts are not part of that API.

Crossref is not in this prototype. OpenAlex already carries DOI and venue for most rows.

### Ranker

BM25 scores each kept paper against the brief, using the title twice and the abstract once, with a short stopword list. The IDF term uses `log(1 + (N − df + 0.5) / (df + 0.5))` so a word that shows up in about half of a short result list still counts. The score is then scaled to 0–100 inside the workbook so the best row in that run is 100. It is a match strength, not a probability that the paper is correct.

The model never assigns this number. Mixing “where should I look next” with “how good is this hit” is how literature tools get sloppy.

### Spreadsheet writer

`openpyxl` writes one sheet, frozen header, filter, and hyperlinks on the DOI and paper link.

## Guardrails

These are part of the design, not polish.

- A row exists only if OpenAlex or arXiv returned it.
- The model never supplies a title, DOI, or link. Those fields are copied from the catalog payload.
- `related_works` and `references` only accept an id that is already in the current result set.
- `finish` is rejected while the result set is empty.
- Repeating a query does not hit the network again.
- If the user set a start year, a search cannot go earlier than that year. If the model picks a later year, the later year wins.
- If the model cannot produce a usable search and the set is still empty, one keyword search runs against OpenAlex so a brief still yields a sheet when the catalog is up.
- At most one search runs at a time. The local model is not safe to generate on two requests at once.

## Project layout

```text
Recognition/
  PROPOSAL.md
  README.md
  pyproject.toml
  src/recognition/
    cli.py          terminal entry
    server.py       HTTP entry and the page
    agent.py        planner loop and guardrails
    llm.py          local GGUF planner
    catalog.py      OpenAlex and arXiv
    rank.py         BM25
    export.py       xlsx
    models.py       paper record and action
    parse.py        model output to an action
  web/
    index.html
    styles.css
    app.js
  tests/
```

Python dependencies are installed with uv. The project is pinned to Python 3.12 so the CPU build of `llama-cpp-python` can be installed from a wheel.

## How a search stays inside 8 GB

- Context window is 1024 tokens. Generation uses 2 CPU threads so the laptop does not run flat out.
- Each planner call is a fresh prompt: the brief, the searches already run, and the top titles. The transcript does not grow without a bound.
- Abstracts stay in the paper store. The model sees titles, years, ids, and scores.
- Each catalog call asks for 25 works. The spreadsheet keeps the best 60 after ranking.
- Embeddings and a larger model are out of this prototype. BM25 is enough to order a few dozen real hits, and it does not load another set of weights.

## What this prototype is for

You can hand it a real brief from your own reading and get a workbook of candidate papers in one sitting. The page is there so someone reviewing the portfolio can watch the agent choose searches.

It will miss papers. Following related work and references is how the second and third searches recover some of those misses. It is not a claim that the review is complete.

Later, without changing the product shape:

- a stricter evaluation set: ten papers you already know should appear, and a count of how many the agent found
- a second, still-small model only if query wording is the thing that fails
- a light embedding reranker, if BM25 keeps obvious mismatches near the top
