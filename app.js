const searchForm = document.querySelector("#search-form");
const searchInput = document.querySelector("#query");
const statusLine = document.querySelector("#index-status");
const crawlForm = document.querySelector("#crawl-form");
const crawlButton = document.querySelector("#crawl-button");
const crawlMessage = document.querySelector("#crawl-message");
const crawlSourcesButton = document.querySelector("#crawl-sources-button");
const sourcesMessage = document.querySelector("#sources-message");
const crawlAdminField = document.querySelector("#crawl-admin-field");
const crawlAdminKey = document.querySelector("#crawl-admin-key");
const resultsSection = document.querySelector("#results-section");
const resultsTitle = document.querySelector("#results-title");
const resultCount = document.querySelector("#result-count");
const resultsList = document.querySelector("#results-list");

async function requestJson(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || `Request failed (${response.status}).`);
  }
  return data;
}

function crawlRequestHeaders(jsonBody = false) {
  const headers = {};
  if (jsonBody) {
    headers["Content-Type"] = "application/json";
  }
  if (!crawlAdminField.hidden && crawlAdminKey.value) {
    headers["X-Autosarch-Admin-Token"] = crawlAdminKey.value;
  }
  return headers;
}

async function configureCrawlAccess() {
  try {
    const config = await requestJson("/api/config");
    crawlAdminField.hidden = !config.crawlRequiresToken;
  } catch (error) {
    crawlMessage.textContent = error.message;
    crawlMessage.className = "message error";
  }
}

async function refreshIndexStatus() {
  try {
    const data = await requestJson("/api/status");
    statusLine.textContent = data.indexed
      ? `${data.indexed} ${data.indexed === 1 ? "page" : "pages"} ready to search.`
      : "No pages indexed yet. Add a website below to get started.";
  } catch (error) {
    statusLine.textContent = error.message;
  }
}

async function refreshSavedCrawlProgress() {
  try {
    const progress = await requestJson("/api/crawl-progress");
    crawlSourcesButton.disabled = progress.running;
    crawlButton.disabled = progress.running;
    if (progress.total) {
      const skipped = progress.results.filter((result) => !result.indexed).length;
      sourcesMessage.textContent = progress.running
        ? `${progress.completed}/${progress.total} sites checked; ${progress.indexed} pages indexed so far…`
        : `${progress.indexed}/${progress.total} pages indexed; ${skipped} source(s) were skipped or blocked.`;
      sourcesMessage.className = `message${progress.running ? "" : skipped ? " warning" : " success"}`;
    }
    if (progress.running) {
      window.setTimeout(refreshSavedCrawlProgress, 1000);
    } else if (progress.total) {
      await refreshIndexStatus();
    }
  } catch (error) {
    sourcesMessage.textContent = error.message;
    sourcesMessage.className = "message error";
  }
}

function showResults(query, results) {
  resultsList.replaceChildren();
  resultsTitle.textContent = `Results for “${query}”`;
  resultCount.textContent = `${results.length} ${results.length === 1 ? "page" : "pages"}`;
  resultsSection.hidden = false;

  if (!results.length) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "No matching pages. Try another search, or crawl a website first.";
    resultsList.append(empty);
    return;
  }

  for (const result of results) {
    const article = document.createElement("article");
    article.className = "result-card";
    const title = document.createElement("a");
    title.className = "result-title";
    title.href = result.url;
    title.target = "_blank";
    title.rel = "noopener noreferrer";
    title.textContent = result.title;
    const url = document.createElement("p");
    url.className = "result-url";
    url.textContent = result.url;
    const snippet = document.createElement("p");
    snippet.className = "result-snippet";
    snippet.textContent = result.snippet || "No page preview available.";
    article.append(title, url, snippet);
    resultsList.append(article);
  }
}

searchForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const query = searchInput.value.trim();
  if (!query) {
    searchInput.focus();
    return;
  }
  resultsTitle.textContent = "Searching…";
  resultsSection.hidden = false;
  resultsList.replaceChildren();
  try {
    const data = await requestJson(`/api/search?q=${encodeURIComponent(query)}&limit=100000`);
    showResults(query, data.results);
  } catch (error) {
    resultsTitle.textContent = "Search unavailable";
    const message = document.createElement("p");
    message.className = "empty-state";
    message.textContent = error.message;
    resultsList.replaceChildren(message);
  }
});

crawlForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  crawlButton.disabled = true;
  crawlButton.textContent = "Crawling…";
  crawlMessage.className = "message";
  crawlMessage.textContent = "Checking robots.txt and indexing pages. This may take a little while.";
  const enteredUrl = document.querySelector("#seed-url").value.trim();
  const url = /^https?:\/\//i.test(enteredUrl) ? enteredUrl : `https://${enteredUrl}`;
  try {
    const data = await requestJson("/api/crawl", {
      method: "POST",
      headers: crawlRequestHeaders(true),
      body: JSON.stringify({
        url,
        maxPages: Number(document.querySelector("#max-pages").value),
        maxDepth: Number(document.querySelector("#max-depth").value),
      }),
    });
    const detail = data.errors.length ? ` ${data.errors.length} page(s) could not be read.` : "";
    crawlMessage.textContent = `${data.message} ${data.indexed} page(s) indexed.${detail}`;
    crawlMessage.classList.add(data.errors.length ? "warning" : "success");
    await refreshIndexStatus();
  } catch (error) {
    crawlMessage.textContent = error.message;
    crawlMessage.classList.add("error");
  } finally {
    crawlButton.disabled = false;
    crawlButton.innerHTML = 'Crawl &amp; index <span aria-hidden="true">↗</span>';
  }
});

crawlSourcesButton.addEventListener("click", async () => {
  crawlSourcesButton.disabled = true;
  crawlButton.disabled = true;
  sourcesMessage.className = "message";
  sourcesMessage.textContent = "Starting a polite crawl of the saved source pages…";
  try {
    await requestJson("/api/crawl-sources", {
      method: "POST",
      headers: crawlRequestHeaders(),
    });
    await refreshSavedCrawlProgress();
  } catch (error) {
    sourcesMessage.textContent = error.message;
    sourcesMessage.className = "message error";
    crawlSourcesButton.disabled = false;
    crawlButton.disabled = false;
  }
});

refreshIndexStatus();
refreshSavedCrawlProgress();
configureCrawlAccess();
