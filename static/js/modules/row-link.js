// Clickable table rows (<tbody data-module="row-link">, <tr data-href="…">): a click anywhere on
// a row opens its page, except on the row's own links, buttons and menus. The name in each row is
// still a real link, so keyboard and no-JavaScript users reach the same page.

const INTERACTIVE = "a, button, input, select, textarea, label, summary, details";

export function init(body) {
  body.addEventListener("click", (event) => {
    const row = event.target.closest("tr[data-href]");
    if (!row || !body.contains(row) || event.target.closest(INTERACTIVE)) return;
    // Selecting text in a row is not a click on it.
    if (window.getSelection && String(window.getSelection())) return;
    if (event.metaKey || event.ctrlKey) {
      window.open(row.dataset.href, "_blank", "noopener");
    } else {
      window.location.assign(row.dataset.href);
    }
  });
}
