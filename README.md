# Recognition

Local literature agent. You describe the research in a few lines. A small model on your machine decides which catalog searches to run. You get an Excel file of real papers from OpenAlex and arXiv, with links so you can check them yourself.

The design is written up in [PROPOSAL.md](PROPOSAL.md).

## Run the page

```bash
uv sync
uv run recognition-web
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

The first search downloads `Qwen2.5-1.5B-Instruct` (Q4, about 1.1 GB) if it is not already cached, then runs it on CPU with 2 threads. Close the browser first. If RAM is already tight, Recognition refuses to load the model instead of pushing the machine into swap. This project is aimed at a laptop with 8 GB of RAM and no NVIDIA GPU.

## Run from the terminal

```bash
uv run recognition search "Indoor face recognition in low light since 2019" --year-from 2019 -o papers.xlsx
```

## Tests

```bash
uv run pytest
```

The tests do not download the model and do not call the catalogs. They check parsing, ranking, the agent loop, the workbook, and the page contract.

## Configuration

`RECOGNITION_MAILTO` is sent with OpenAlex requests so they stay in the polite pool. The default is `recognition@example.com`. Set it to an email you actually read if you use this heavily.
