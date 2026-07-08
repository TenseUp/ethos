/**
 * Service worker: performs the cross-marketplace fetches and talks to the
 * backend. Runs here (not in the content script) deliberately — a service
 * worker's fetches are governed by the extension's own host_permissions,
 * not the CSP of the page the user is looking at, and MV3 content scripts
 * increasingly can't rely on being CSP-unrestricted for cross-origin fetch.
 * This is also where retry/backoff for the backend call lives, so a single
 * flaky request doesn't surface as a broken overlay to the user.
 */

const DEFAULT_BACKEND_URL = "http://127.0.0.1:8000";

const SEARCH_URL_BUILDERS = {
  amazon: (query) => `https://www.amazon.com/s?k=${encodeURIComponent(query)}`,
  temu: (query) => `https://www.temu.com/search_result.html?search_key=${encodeURIComponent(query)}`,
};

async function getBackendUrl() {
  const stored = await chrome.storage.sync.get(["backendUrl"]);
  return stored.backendUrl || DEFAULT_BACKEND_URL;
}

async function fetchWithRetry(url, options, attempts = 3) {
  let lastError;
  for (let i = 0; i < attempts; i++) {
    try {
      const response = await fetch(url, options);
      if (response.ok) return response;
      lastError = new Error(`HTTP ${response.status}`);
    } catch (err) {
      lastError = err;
    }
    // Exponential backoff with jitter — avoids hammering a marketplace or a
    // momentarily-restarting local backend.
    const backoffMs = 300 * 2 ** i + Math.random() * 150;
    await new Promise((resolve) => setTimeout(resolve, backoffMs));
  }
  throw lastError;
}

async function fetchMarketplaceHtml(marketplace, query) {
  const buildUrl = SEARCH_URL_BUILDERS[marketplace];
  if (!buildUrl) return null;
  try {
    const response = await fetchWithRetry(buildUrl(query), { credentials: "omit" }, 2);
    return await response.text();
  } catch (err) {
    console.warn(`[Ethos] failed to fetch ${marketplace} search results:`, err);
    return null;
  }
}

async function handleCompareRequest(source) {
  const otherMarketplaces = Object.keys(SEARCH_URL_BUILDERS).filter(
    (m) => m !== source.marketplace
  );

  const pages = await Promise.all(
    otherMarketplaces.map(async (marketplace) => {
      const html = await fetchMarketplaceHtml(marketplace, source.title);
      return html ? { marketplace, html } : null;
    })
  );

  const candidatePages = pages.filter(Boolean);
  if (candidatePages.length === 0) {
    return { results: [], warnings: ["couldn't reach any comparison marketplace"] };
  }

  const backendUrl = await getBackendUrl();
  const response = await fetchWithRetry(`${backendUrl}/api/compare`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source, candidate_pages: candidatePages }),
  });

  return response.json();
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message.type !== "ETHOS_COMPARE_REQUEST") return false;

  handleCompareRequest(message.source)
    .then((result) => sendResponse({ ok: true, result }))
    .catch((err) => sendResponse({ ok: false, error: String(err) }));

  return true; // keep the message channel open for the async response
});
