// Expense form: possible-duplicate warning and the invoice-line picker (contracts/ajax.md Accounts).
import { fetchJSON } from "../utils/api.js";
import { debounce, el } from "../utils/dom.js";

export function init(root) {
  const box = root.querySelector("[data-duplicate-result]");
  const field = (name) => root.querySelector(`[name=${name}]`);

  const checkDuplicate = debounce(async () => {
    const params = new URLSearchParams({
      spent_on: field("spent_on").value,
      amount: field("amount").value,
      category: field("category").value,
      payee: field("payee").value,
    });
    if (!params.get("spent_on") || !params.get("amount") || !params.get("category")) return;
    try {
      const data = await fetchJSON(`${root.dataset.duplicateUrl}?${params.toString()}`);
      box.replaceChildren();
      box.hidden = !data.duplicate;
      if (data.duplicate) {
        box.append("Possible duplicate of ", el("a", { href: data.expense.url, text: data.expense.number }), ". You can still save it.");
      }
    } catch {
      box.hidden = true;
    }
  }, 400);
  ["spent_on", "amount", "category", "payee"].forEach((name) => {
    field(name)?.addEventListener("input", checkDuplicate);
    field(name)?.addEventListener("change", checkDuplicate);
  });

  const query = field("line_query");
  const results = root.querySelector("[data-line-results]");
  const hidden = field("invoice_line");
  if (!query || !results || !hidden) return;
  query.addEventListener(
    "input",
    debounce(async () => {
      results.replaceChildren();
      if (query.value.trim().length < 2) return;
      try {
        const data = await fetchJSON(`${root.dataset.lineUrl}?q=${encodeURIComponent(query.value.trim())}`);
        data.results.forEach((row) => {
          const button = el("button", { type: "button", className: "btn btn-link btn-sm p-0", text: row.label });
          button.addEventListener("click", () => {
            hidden.value = row.id;
            query.value = row.label;
            results.replaceChildren(el("li", { text: `Linked: ${row.label}` }));
          });
          results.append(el("li", {}, [button]));
        });
        if (!data.results.length) results.append(el("li", { className: "text-body-secondary", text: "No matching lines." }));
      } catch {
        results.append(el("li", { className: "text-danger", text: "Could not search." }));
      }
    }, 300),
  );
}
