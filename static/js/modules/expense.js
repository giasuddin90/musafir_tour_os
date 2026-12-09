// Expense form: possible-duplicate warning and the invoice-line picker (contracts/ajax.md Accounts).
import { fetchJSON } from "../utils/api.js";
import { debounce, el } from "../utils/dom.js";

export function init(root) {
  const box = root.querySelector("[data-duplicate-result]");
  const text = root.querySelector("[data-duplicate-text]");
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
      text.replaceChildren();
      box.hidden = !data.duplicate;
      if (data.duplicate) {
        text.append(
          "This looks like an expense already saved: ",
          el("a", { className: "mf-id", href: data.expense.url, text: data.expense.number }),
          ". Tick the box to save it anyway.",
        );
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
          const button = el("button", { type: "button", className: "exp-form__pick", text: row.label });
          button.addEventListener("click", () => {
            hidden.value = row.id;
            query.value = row.label;
            results.replaceChildren(el("li", { className: "exp-form__linked", text: `Linked: ${row.label}` }));
          });
          results.append(el("li", {}, [button]));
        });
        if (!data.results.length) results.append(el("li", { className: "exp-form__muted", text: "No bookings match. Try an invoice number, customer or PNR." }));
      } catch {
        results.append(el("li", { className: "exp-form__error", text: "Could not search bookings. Check your connection and try again." }));
      }
    }, 300),
  );
}
