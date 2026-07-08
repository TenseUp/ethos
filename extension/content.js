/**
 * Reads the product the user is currently looking at (same-origin DOM read,
 * so this always works regardless of any other site's CSP), asks the
 * background worker to find and rank comparable listings elsewhere, and
 * renders the result as a floating panel.
 *
 * Extraction is best-effort and marketplace-specific. If a marketplace
 * changes its DOM and extraction fails, this fails silently (no overlay) —
 * an extension that shows nothing is fine; one that shows a wrong product
 * comparison is not.
 */

function parsePrice(text) {
  if (!text) return null;
  const match = text.replace(/,/g, "").match(/[\d.]+/);
  return match ? parseFloat(match[0]) : null;
}

function extractAmazonProduct() {
  // Amazon's product page markup varies a lot by category/experiment bucket
  // (gaming chairs, electronics, etc. render different price widgets), so
  // try several selectors in priority order rather than one fixed pair.
  const titleEl =
    document.querySelector("#productTitle") ||
    document.querySelector("#title #productTitle") ||
    document.querySelector("h1.product-title-word-break") ||
    document.querySelector("h1#title");

  // A page can have dozens of `.a-price .a-offscreen` nodes (related/sponsored
  // product carousels, strikethrough "was" prices, etc.), and many are blank
  // placeholder spans — so querySelector() returning *an* element proves
  // nothing. Walk every candidate in priority order and take the first one
  // that actually parses to a real number.
  const priceSelectors = [
    "#corePriceDisplay_desktop_feature_div .a-price .a-offscreen",
    "#corePrice_feature_div .a-price .a-offscreen",
    ".priceToPay .a-offscreen",
    "#apex_desktop .a-price .a-offscreen",
    ".a-price .a-offscreen",
    "#priceblock_ourprice",
    "#priceblock_dealprice",
  ];

  let price = null;
  let priceElFound = false;
  for (const selector of priceSelectors) {
    for (const el of document.querySelectorAll(selector)) {
      priceElFound = true;
      const parsed = parsePrice(el.textContent);
      if (parsed !== null) {
        price = parsed;
        break;
      }
    }
    if (price !== null) break;
  }

  const title = titleEl ? titleEl.textContent.trim() : null;

  if (!title || price === null) {
    console.warn(
      "[Ethos] couldn't extract product from this Amazon page — title:",
      title,
      "a price element existed but none parsed:",
      priceElFound
    );
    return null;
  }
  return { marketplace: "amazon", title, price };
}

function extractTemuProduct() {
  // Temu's product page ships a hydration JSON blob just like search results
  // (see backend/app/scrapers/temu_parser.py) — prefer that over DOM
  // scraping here too, for the same stability reasons.
  const scripts = document.querySelectorAll("script");
  for (const script of scripts) {
    const match = script.textContent.match(/window\.__INITIAL_STATE__\s*=\s*(\{.*?\});/s);
    if (!match) continue;
    try {
      const data = JSON.parse(match[1]);
      const found = findProductInJson(data);
      if (found) return found;
    } catch (_) {
      continue;
    }
  }

  // DOM fallback, best-effort.
  const titleEl = document.querySelector("h1");
  const priceEl = document.querySelector("[class*='price']");
  const title = titleEl ? titleEl.textContent.trim() : null;
  const price = parsePrice(priceEl ? priceEl.textContent : null);
  if (!title || price === null) return null;
  return { marketplace: "temu", title, price };
}

function findProductInJson(node, depth = 0) {
  if (depth > 12 || node === null || typeof node !== "object") return null;
  if (!Array.isArray(node)) {
    const keys = Object.keys(node).map((k) => k.toLowerCase());
    const hasTitle = keys.includes("title") || keys.includes("goods_name");
    const hasPrice = keys.some((k) => ["price", "min_price", "saleprice", "sale_price"].includes(k));
    if (hasTitle && hasPrice) {
      const title = node.title || node.goods_name;
      const rawPrice = node.price ?? node.min_price ?? node.salePrice ?? node.sale_price;
      const price = typeof rawPrice === "number" ? rawPrice / 100 : null;
      if (title && price !== null) return { marketplace: "temu", title, price };
    }
  }
  const values = Array.isArray(node) ? node : Object.values(node);
  for (const v of values) {
    const found = findProductInJson(v, depth + 1);
    if (found) return found;
  }
  return null;
}

function extractCurrentProduct() {
  const host = window.location.hostname;
  if (host.includes("amazon.com")) return extractAmazonProduct();
  if (host.includes("temu.com")) return extractTemuProduct();
  return null;
}

function renderPanel(state) {
  const existing = document.getElementById("ethos-panel");
  if (existing) existing.remove();

  const panel = document.createElement("div");
  panel.id = "ethos-panel";

  if (state.status === "loading") {
    panel.innerHTML = `
      <div class="ethos-header">
        <span class="ethos-logo">Ethos</span>
        <button class="ethos-close">&times;</button>
      </div>
      <div class="ethos-body ethos-loading">Searching for reliable alternatives…</div>
    `;
  } else if (state.status === "error") {
    panel.innerHTML = `
      <div class="ethos-header">
        <span class="ethos-logo">Ethos</span>
        <button class="ethos-close">&times;</button>
      </div>
      <div class="ethos-body ethos-error">${escapeHtml(state.message)}</div>
    `;
  } else {
    const items = state.results
      .slice(0, 5)
      .map((r) => {
        const trustPct = Math.round(r.trust_score * 100);
        const flag = r.price_flag
          ? `<div class="ethos-flag">⚠ ${escapeHtml(r.price_flag)}</div>`
          : "";
        const reasons = r.trust_reasons
          .map((reason) => `<li>${escapeHtml(reason)}</li>`)
          .join("");
        return `
          <a class="ethos-item" href="${escapeAttr(r.url)}" target="_blank" rel="noopener">
            <div class="ethos-item-top">
              <span class="ethos-marketplace">${escapeHtml(r.marketplace)}</span>
              <span class="ethos-price">${r.price != null ? "$" + r.price.toFixed(2) : "—"}</span>
            </div>
            <div class="ethos-title">${escapeHtml(r.title)}</div>
            <div class="ethos-trust-bar">
              <div class="ethos-trust-fill" style="width:${trustPct}%"></div>
              <span class="ethos-trust-label">${trustPct}% trust</span>
            </div>
            ${reasons ? `<ul class="ethos-reasons">${reasons}</ul>` : ""}
            ${flag}
          </a>
        `;
      })
      .join("");

    panel.innerHTML = `
      <div class="ethos-header">
        <span class="ethos-logo">Ethos</span>
        <button class="ethos-close">&times;</button>
      </div>
      <div class="ethos-body">
        ${
          items ||
          '<div class="ethos-empty">No sufficiently trustworthy matches found elsewhere.</div>'
        }
      </div>
    `;
  }

  document.body.appendChild(panel);
  panel.querySelector(".ethos-close").addEventListener("click", () => panel.remove());
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str ?? "";
  return div.innerHTML;
}

function escapeAttr(str) {
  return escapeHtml(str).replace(/"/g, "&quot;");
}

async function main() {
  console.log("[Ethos] content script loaded on", window.location.href);
  const product = extractCurrentProduct();
  if (!product) {
    console.warn("[Ethos] no product detected on this page — staying silent");
    return;
  }
  console.log("[Ethos] detected product:", product);

  renderPanel({ status: "loading" });

  chrome.runtime.sendMessage(
    { type: "ETHOS_COMPARE_REQUEST", source: product },
    (response) => {
      if (chrome.runtime.lastError) {
        renderPanel({ status: "error", message: "Ethos couldn't reach its backend." });
        return;
      }
      if (!response || !response.ok) {
        renderPanel({ status: "error", message: response?.error || "Something went wrong." });
        return;
      }
      renderPanel({ status: "done", results: response.result.results || [] });
    }
  );
}

main();
