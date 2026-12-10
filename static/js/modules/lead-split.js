// Lead list master–detail: picking a row loads that lead into the side panel in place,
// so the list keeps its scroll position. Without JavaScript the row links load the page
// with ?lead= as before; if the in-place load fails, the link is followed the normal way.
import { fetchHTML } from "../utils/api.js";

const PANEL = "[data-lead-panel]";
const ROW = "[data-lead]";

// Below 992px the panel sits above the list instead of beside it.
const stacked = window.matchMedia("(max-width: 991.98px)");

function markActive(root, leadId) {
  root.querySelectorAll(ROW).forEach((row) => {
    const active = row.dataset.lead === leadId;
    row.classList.toggle("mf-row--active", active);
    if (active) row.setAttribute("aria-current", "true");
    else row.removeAttribute("aria-current");
  });
}

// Scroll a stacked panel to the top of the screen. The top bar is pinned from 576px and wraps
// onto two lines on tablets, so its real height is measured rather than taken from CSS.
function bringIntoView(panel) {
  const bar = document.querySelector(".app-topbar");
  const pinned = bar && window.getComputedStyle(bar).position === "sticky";
  const gap = parseFloat(window.getComputedStyle(panel).scrollMarginTop) || 0;
  const offset = (pinned ? bar.getBoundingClientRect().height : 0) + gap;
  window.scrollTo({ top: window.scrollY + panel.getBoundingClientRect().top - offset });
}

function isPlainClick(event) {
  return (
    !event.defaultPrevented &&
    event.button === 0 &&
    !event.metaKey &&
    !event.ctrlKey &&
    !event.shiftKey &&
    !event.altKey
  );
}

export function init(root) {
  let pending = null;

  async function show(url, { push }) {
    const panel = root.querySelector(PANEL);
    if (!panel) {
      window.location.assign(url);
      return;
    }
    if (pending) pending.abort();
    pending = new AbortController();
    panel.setAttribute("aria-busy", "true");
    try {
      const html = await fetchHTML(url, { signal: pending.signal });
      const fresh = new DOMParser().parseFromString(html, "text/html").querySelector(PANEL);
      if (!fresh) throw new Error("The response has no lead panel");
      panel.replaceWith(fresh);
      markActive(root, fresh.dataset.leadPanel);
      root.classList.add("crm-split--picked");
      if (push) window.history.pushState({ leadSplit: true }, "", url);
      if (stacked.matches) bringIntoView(fresh);
    } catch (err) {
      if (err.name === "AbortError") return;
      window.location.assign(url);
    }
  }

  root.addEventListener("click", (event) => {
    const row = event.target.closest(ROW);
    if (!row || !root.contains(row) || !isPlainClick(event)) return;
    event.preventDefault();
    if (row.getAttribute("aria-current") === "true" && !stacked.matches) return;
    show(row.href, { push: true });
  });

  // Back and forward step through the leads picked on this page.
  window.history.replaceState({ leadSplit: true }, "", window.location.href);
  window.addEventListener("popstate", (event) => {
    if (event.state && event.state.leadSplit) show(window.location.href, { push: false });
  });
}
