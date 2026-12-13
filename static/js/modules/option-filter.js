// Long multi-select lists (an article's countries): a search box that narrows the options and a
// line of the options already picked, so a choice far down the list stays visible. Without
// JavaScript the plain list still works.

import { el } from "../utils/dom.js";

export function init(root) {
  const select = root.querySelector("select[multiple]");
  if (!select) return;
  const { filterLabel = "Find", selectedLabel = "Selected", noneLabel = "" } = root.dataset;
  const options = Array.from(select.options);

  const input = el("input", {
    class: "form-control mf-option-filter__input",
    type: "search",
    id: `${select.id}-filter`,
    placeholder: filterLabel,
    autocomplete: "off",
  });
  const label = el("label", { class: "visually-hidden", for: input.id }, filterLabel);
  const summary = el("p", { class: "mf-option-filter__picked", "aria-live": "polite" });
  select.before(label, input);
  select.after(summary);

  const showPicked = () => {
    const picked = options.filter((o) => o.selected).map((o) => o.textContent.trim());
    summary.textContent = `${selectedLabel}: ${picked.length ? picked.join(", ") : noneLabel}`;
  };

  input.addEventListener("input", () => {
    const term = input.value.trim().toLowerCase();
    options.forEach((o) => {
      o.hidden = term !== "" && !o.textContent.toLowerCase().includes(term);
    });
  });
  select.addEventListener("change", showPicked);
  showPicked();
}
