// Customer list master–detail: picking a customer loads their profile beside the list in place,
// so the list keeps its page, scroll position and highlighted row (as on the lead list).
// Without JavaScript the row links open the profile page; if the in-place load fails, the link
// is followed the normal way.
import { fetchHTML } from "../utils/api.js";
import { initModules } from "../utils/modules.js";

const VIEW = "[data-customer-view]";
const ROW = "[data-customer]";
const ACTIONS = ".app-topbar__actions";

// Below 992px the list hides once a customer is picked, so the profile starts at the top.
const stacked = window.matchMedia("(max-width: 991.98px)");

function markActive(root, customerId) {
  root.querySelectorAll(ROW).forEach((row) => {
    const active = row.dataset.customer === customerId;
    row.classList.toggle("mf-row--active", active);
    if (active) row.setAttribute("aria-current", "page");
    else row.removeAttribute("aria-current");
  });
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
    const view = root.querySelector(VIEW);
    if (!view) {
      window.location.assign(url);
      return;
    }
    if (pending) pending.abort();
    pending = new AbortController();
    view.setAttribute("aria-busy", "true");
    try {
      const html = await fetchHTML(url, { signal: pending.signal });
      const doc = new DOMParser().parseFromString(html, "text/html");
      const fresh = doc.querySelector(VIEW);
      if (!fresh) throw new Error("The response has no customer view");
      view.replaceWith(fresh);
      // The profile and the bare list show different top-bar actions (one primary button each).
      const actions = document.querySelector(ACTIONS);
      const freshActions = doc.querySelector(ACTIONS);
      if (actions && freshActions) actions.replaceChildren(...freshActions.childNodes);
      document.title = doc.title;
      const picked = fresh.dataset.customerView;
      markActive(root, picked);
      root.classList.toggle("crm-split--picked", Boolean(picked));
      if (push) window.history.pushState({ customerSplit: true }, "", url);
      initModules(fresh);
      if (stacked.matches) window.scrollTo({ top: 0 });
    } catch (err) {
      if (err.name === "AbortError") return;
      window.location.assign(url);
    }
  }

  root.addEventListener("click", (event) => {
    const row = event.target.closest(ROW);
    if (!row || !root.contains(row) || !isPlainClick(event)) return;
    event.preventDefault();
    if (row.getAttribute("aria-current") === "page") return;
    show(row.href, { push: true });
  });

  // Back and forward step through the customers picked on this page.
  window.history.replaceState({ customerSplit: true }, "", window.location.href);
  window.addEventListener("popstate", (event) => {
    if (event.state && event.state.customerSplit) show(window.location.href, { push: false });
  });
}
