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
const recordList = document.querySelector("#records");
const recordsEmpty = document.querySelector("#records-empty");
const newSearch = document.querySelector("#new-search");

let records = [];
let selectedFile = "";

newSearch.addEventListener("click", () => {
  selectedFile = "";
  briefInput.value = "";
  yearInput.value = "";
  hide(results);
  hide(activity);
  hide(errorBox);
  log.replaceChildren();
  renderRecords();
});

recordList.addEventListener("click", (event) => {
  const deleteButton = event.target.closest("[data-delete]");
  if (deleteButton) {
    event.preventDefault();
    removeRecord(deleteButton.dataset.delete);
    return;
  }
  const openButton = event.target.closest("[data-open]");
  if (openButton) openRecord(openButton.dataset.open);
});

loadRecords();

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
    selectedFile = event.saved || "";
    renderPapers(event.papers || [], event.download);
    loadRecords();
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
  if (typeof downloadPath === "string" && downloadPath.startsWith("/api/files/") && !downloadPath.includes("..")) {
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

async function loadRecords() {
  const response = await fetch("/api/files");
  if (!response.ok) return;
  records = await response.json();
  renderRecords();
}

function renderRecords() {
  recordList.replaceChildren();
  recordsEmpty.hidden = records.length > 0;
  for (const record of records) {
    const item = document.createElement("li");
    item.className = record.file === selectedFile ? "record active" : "record";
    const open = document.createElement("button");
    open.type = "button";
    open.className = "thread";
    open.dataset.open = record.file;
    const title = document.createElement("strong");
    title.textContent = excerpt(record.brief);
    const when = document.createElement("small");
    when.textContent = formatWhen(record.created);
    open.append(title, when);
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "delete";
    remove.dataset.delete = record.file;
    remove.textContent = "Delete";
    remove.setAttribute("aria-label", `Delete ${excerpt(record.brief)}`);
    item.append(open, remove);
    recordList.append(item);
  }
}

async function openRecord(file) {
  hide(errorBox);
  const response = await fetch(`/api/files/${encodeURIComponent(file)}/rows`);
  if (!response.ok) {
    showError("That saved search could not be opened.");
    loadRecords();
    return;
  }
  const record = await response.json();
  selectedFile = record.file;
  briefInput.value = record.brief || "";
  yearInput.value = record.year_from || "";
  hide(activity);
  renderPapers(record.papers || [], `/api/files/${record.file}`);
  renderRecords();
}

async function removeRecord(file) {
  const record = records.find((item) => item.file === file);
  const label = excerpt(record ? record.brief : file);
  if (!window.confirm(`Delete “${label}” and its Excel file?`)) return;
  const response = await fetch(`/api/files/${encodeURIComponent(file)}`, { method: "DELETE" });
  if (!response.ok) {
    showError("That file could not be deleted.");
    return;
  }
  if (selectedFile === file) {
    selectedFile = "";
    hide(results);
  }
  await loadRecords();
}

function excerpt(text) {
  const value = String(text || "Saved search").replace(/\s+/g, " ").trim();
  return value.length > 88 ? `${value.slice(0, 85)}…` : value;
}

function formatWhen(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function setBusy(busy) {
  runButton.disabled = busy;
  runButton.textContent = busy ? "Searching…" : "Search papers";
}

function show(node) { node.hidden = false; }
function hide(node) { node.hidden = true; }
