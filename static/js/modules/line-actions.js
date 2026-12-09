// Reissue / refund pages: live preview of the resulting amounts before saving.
import { fetchJSON } from "../utils/api.js";
import { debounce, formatBDT } from "../utils/dom.js";

const MONEY_KEYS = new Set([
  "invoice_total_after", "balance_due_after", "line_profit_after", "vendor_balance_after", "line_current_total",
  "paid_for_line", "revenue_reversed", "customer_refund", "customer_still_owes", "vendor_penalty",
]);

// `PARTIALLY_PAID` → `Partially paid` (status codes read as words).
const sentence = (value) => {
  const text = String(value).replace(/_/g, " ").toLowerCase();
  return text.charAt(0).toUpperCase() + text.slice(1);
};

export function init(root) {
  const form = root.querySelector("form");
  const preview = root.querySelector("[data-preview]");
  const errorBox = root.querySelector(".js-error");
  const fields = root.dataset.kind === "reissue" ? ["vendor_cost", "customer_charge"] : ["vendor_refund_amount", "refund_charge"];

  const update = debounce(async () => {
    const body = {};
    fields.forEach((name) => {
      body[name] = form.querySelector(`[name=${name}]`)?.value || "0";
    });
    try {
      const data = await fetchJSON(root.dataset.previewUrl, { method: "POST", body });
      errorBox.hidden = true;
      preview.querySelectorAll("[data-key]").forEach((dd) => {
        const value = data[dd.dataset.key];
        dd.textContent = value === undefined || value === null ? "—" : MONEY_KEYS.has(dd.dataset.key) ? formatBDT(value) : sentence(value);
      });
    } catch (err) {
      errorBox.textContent = err.message || "Could not preview.";
      errorBox.hidden = false;
    }
  }, 300);

  form.addEventListener("input", update);
  update();
}
