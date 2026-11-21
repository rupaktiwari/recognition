const form = document.querySelector("#search-form");
const briefInput = document.querySelector("#brief");
const yearInput = document.querySelector("#year-from");
const stepsInput = document.querySelector("#max-steps");
const runButton = document.querySelector("#run");
const errorBox = document.querySelector("#error");
const activity = document.querySelector("#activity");
const log = document.querySelector("#log");
const results = document.querySelector("#results");
const resultsTitle = document.querySelector("#results-title");
const download = document.querySelector("#download");
const rows = document.querySelector("#rows");

form.addEventListener("submit", (event) => {
  event.preventDefault();
  startSearch();
});

async function startSearch() {
  const brief = briefInput.value.trim();
  const yearRaw = yearInput.value.trim();
  const payload = {
    brief,
    year_from: yearRaw ? Number(yearRaw) : null,
    max_steps: Number(stepsInput.value || 5),
  };

  setBusy(true);
  hide(errorBox);
  log.replaceChildren();
  rows.replaceChildren();
  hide(results);
  show(activity);
  addLog("Sending the brief.");

  try {
    const response = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const payloadError = await response.json().catch(() => ({}));
      const detail = payloadError.error || validationMessage(payloadError) || "Search failed.";
      throw new Error(detail);
    }
    await readEvents(response);
  } catch (error) {
    showError(error.message || "Search failed.");
  } finally {
    setBusy(false);
  }
}

async function readEvents(response) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const chunk = await reader.read();
    if (chunk.done) break;
    buffer += decoder.decode(chunk.value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop();
    for (const line of lines) {
      if (line.trim()) handleEvent(JSON.parse(line));
    }
  }
  if (buffer.trim()) handleEvent(JSON.parse(buffer));
}

function handleEvent(event) {
  if (event.type === "status") {
    addLog(event.message);
    return;
  }
  if (event.type === "step") {
    addLog(`${event.action}: ${event.detail}`, `+${event.added}`);
    return;
  }
  if (event.type === "error") {
    showError(event.message || "Search failed.");
    return;
  }
  if (event.type === "result") {
    renderPapers(event.papers || [], event.download);
  }
}

function renderPapers(papers, downloadPath) {
  rows.replaceChildren();
  for (const paper of papers) {
    const row = document.createElement("tr");
    row.append(
      titleCell(paper),
      textCell(paper.publication_date),
      textCell(paper.published_on),
      textCell(paper.citation_count),
      textCell(paper.relevance),
      textCell(paper.found_via),
    );
    rows.append(row);
  }
  resultsTitle.textContent = `${papers.length} paper${papers.length === 1 ? "" : "s"}`;
  if (typeof downloadPath === "string" && downloadPath.startsWith("/api/download/")) {
    download.href = downloadPath;
  }
  show(results);
}

function titleCell(paper) {
  const cell = document.createElement("td");
  const url = safeUrl(paper.paper_link);
  const title = document.createElement(url ? "a" : "span");
  title.textContent = paper.title || "Untitled";
  if (url) {
    title.href = url;
    title.target = "_blank";
    title.rel = "noopener noreferrer";
  }
  cell.append(title);
  if (paper.authors) {
    const authors = document.createElement("span");
    authors.className = "authors";
    authors.textContent = paper.authors;
    cell.append(authors);
  }
  return cell;
}

function textCell(value) {
  const cell = document.createElement("td");
  cell.textContent = value == null || value === "" ? "—" : String(value);
  return cell;
}

function addLog(message, extra) {
  const item = document.createElement("li");
  item.textContent = message;
  if (extra) {
    const note = document.createElement("span");
    note.textContent = ` ${extra}`;
    item.append(note);
  }
  log.append(item);
}

function showError(message) {
  errorBox.textContent = message;
  show(errorBox);
}

function validationMessage(payload) {
  const detail = payload && payload.detail;
  if (!Array.isArray(detail) || !detail.length) return "";
  return detail[0].msg || "Check the brief and try again.";
}

function safeUrl(value) {
  try {
    const url = new URL(value);
    if (url.protocol === "http:" || url.protocol === "https:") return url.href;
  } catch (_error) {
    return "";
  }
  return "";
}

function setBusy(busy) {
  runButton.disabled = busy;
  runButton.textContent = busy ? "Searching…" : "Search papers";
}

function show(node) { node.hidden = false; }
function hide(node) { node.hidden = true; }
