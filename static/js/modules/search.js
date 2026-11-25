// Live duplicate check on customer and lead forms (contracts/ajax.md duplicate-check).
import { fetchJSON } from "../utils/api.js";
import { debounce, el } from "../utils/dom.js";

export function init(root) {
  const url = root.dataset.duplicateUrl;
  const box = root.querySelector("[data-duplicate-result]");
  const inputs = root.querySelectorAll("[data-duplicate-check]");
  if (!url || !box || !inputs.length) return;

  const check = debounce(async () => {
    const params = new URLSearchParams();
    inputs.forEach((input) => {
      if (input.value.trim()) params.set(input.dataset.duplicateCheck, input.value.trim());
    });
    if (![...params.keys()].length) {
      box.hidden = true;
      return;
    }
    try {
      const data = await fetchJSON(`${url}?${params.toString()}`);
      box.replaceChildren();
      if (!data.matches.length) {
        box.hidden = true;
        return;
      }
      box.append(el("strong", { text: data.conflict ? "Conflicting matches: " : "Existing customer: " }));
      data.matches.forEach((m, i) => {
        if (i) box.append(", ");
        box.append(m.url ? el("a", { href: m.url, text: m.name }) : el("span", { text: m.name }));
        box.append(` (${m.matched_on})`);
      });
      box.hidden = false;
    } catch {
      box.hidden = true;
    }
  }, 400);

  inputs.forEach((input) => input.addEventListener("input", check));
}
