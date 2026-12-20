// Invoice screen (prototype "New invoice"): item rows added from a <template>, a details row per item
// showing only its type's fields, defaults from the service list, live totals, margin and balance
// via invoice-price, and the payment method picker. Payment form: duplicate check.
import { fetchHTML, fetchJSON } from "../utils/api.js";
import { debounce, formatBDT } from "../utils/dom.js";

// Record payment: live "applied / kept as credit" split under the invoice list.
function initPaymentSplit(root) {
  const split = root.querySelector("[data-split]");
  const amount = root.querySelector("[name=amount]");
  if (!split || !amount) return;
  const inputs = [...root.querySelectorAll(".pay-alloc__input")];
  const toCents = (value) => Math.round((parseFloat(value) || 0) * 100);
  const update = () => {
    const applied = inputs.reduce((sum, input) => sum + toCents(input.value), 0);
    const left = toCents(amount.value) - applied;
    split.querySelector("[data-applied]").textContent = formatBDT(applied / 100);
    const leftNode = split.querySelector("[data-left]");
    leftNode.textContent = left < 0 ? `${formatBDT(left / 100)} (${split.dataset.overLabel})` : formatBDT(left / 100);
    leftNode.classList.toggle("text-danger", left < 0);
  };
  [amount, ...inputs].forEach((input) => input.addEventListener("input", update));
  split.hidden = false;
  update();
}

function initPaymentForm(root) {
  initPaymentSplit(root);
  const url = root.dataset.duplicateUrl;
  const box = root.querySelector("[data-duplicate-result]");
  const methods = [...root.querySelectorAll("[name=method]")];
  const reference = root.querySelector("[name=reference]");
  if (!url || !box || !methods.length || !reference) return;
  const methodValue = () => (methods.find((m) => m.checked) || methods[0]).value;
  const check = debounce(async () => {
    if (!reference.value.trim()) {
      box.hidden = true;
      return;
    }
    try {
      const data = await fetchJSON(`${url}?method=${encodeURIComponent(methodValue())}&reference=${encodeURIComponent(reference.value.trim())}`);
      box.hidden = !data.duplicate;
      if (data.duplicate) box.textContent = `Possible duplicate: ${data.payment.number} (${formatBDT(data.payment.amount)}, ${data.payment.date}).`;
    } catch {
      box.hidden = true;
    }
  }, 400);
  reference.addEventListener("input", check);
  methods.forEach((m) => m.addEventListener("change", check));
}

const REFERENCE_HINTS = {
  CASH: ["Receipt no.", "MR-0000"],
  BANK_TRANSFER: ["Bank reference", "Bank / cheque no."],
  BKASH: ["bKash TrxID", "9KD27XQ1"],
  NAGAD: ["Nagad TxnID", "72HF0P3K"],
  CARD: ["Card slip no.", "Last 4 digits / slip"],
};

export function init(root) {
  if (root.dataset.mode === "payment") {
    initPaymentForm(root);
    return;
  }
  const list = root.querySelector("[data-lines]");
  const template = root.querySelector("template[data-line-template]");
  const total = root.querySelector("input[name$=TOTAL_FORMS]");
  const addButton = root.querySelector("[data-add-line]");
  const errorBox = root.querySelector(".js-error");
  const servicesNode = document.getElementById("service-list");
  const catalogue = servicesNode ? JSON.parse(servicesNode.textContent) : [];
  const payAmount = root.querySelector("[name=pay_amount]");
  const payButton = root.querySelector("[data-pay-button]");
  const payReference = root.querySelector("[name=pay_reference]");
  const payReferenceLabel = payReference ? root.querySelector(`label[for="${payReference.id}"]`) : null;
  const payButtonText = payButton ? payButton.textContent.trim() : "";
  let grandTotal = null;

  const set = (selector, text) => {
    const node = root.querySelector(selector);
    if (node) node.textContent = text;
  };
  const isRemoved = (line) => Boolean(line.querySelector("[name$=DELETE]")?.checked);
  const activeLines = () => Array.from(list.querySelectorAll("[data-line]")).filter((l) => !isRemoved(l));

  function syncType(line) {
    const type = line.querySelector("select[name$=service_type]").value;
    line.querySelectorAll("[data-detail-for]").forEach((box) => {
      box.hidden = !box.dataset.detailFor.split(" ").includes(type);
    });
  }

  function renumber() {
    list.querySelectorAll("[data-line]").forEach((line, i) => {
      line.querySelector("[data-line-no]").textContent = String(i + 1);
    });
  }

  function setDetails(line, open) {
    const details = line.querySelector("[data-line-details]");
    const toggle = line.querySelector("[data-toggle-details]");
    details.hidden = !open;
    toggle.setAttribute("aria-expanded", String(open));
  }

  function lineData(line) {
    const value = (suffix) => line.querySelector(`[name$="-${suffix}"]`)?.value || "";
    return {
      service_type: value("service_type"),
      quantity: value("quantity") || "1",
      unit_price: value("unit_price") || "0",
      discount: value("discount") || "0",
      vendor_cost: value("vendor_cost") || null,
      traveller_ids: Array.from(line.querySelector("select[name$=travellers]")?.selectedOptions || []).map((o) => o.value),
    };
  }

  function updateBalance() {
    const received = Number(payAmount?.value || 0);
    set("[data-received]", formatBDT(received));
    set("[data-balance]", grandTotal === null ? "—" : formatBDT(grandTotal - received));
    if (payButton) {
      const method = root.querySelector("[name=pay_method]:checked");
      const label = method ? root.querySelector(`label[for="${method.id}"]`).textContent.trim() : "";
      payButton.textContent = received > 0 ? `Issue and record ${formatBDT(received)} by ${label}` : payButtonText;
    }
  }

  function updateMargin(lines, rows) {
    if (!root.querySelector("[data-margin]")) return;
    let cost = 0;
    let profit = 0;
    let sales = 0;
    let counted = 0;
    rows.forEach((row, i) => {
      if (row.profit === undefined || row.profit === null) return;
      const lineTotal = Number(row.line_total);
      counted += 1;
      sales += lineTotal;
      profit += Number(row.profit);
      cost += lineTotal - Number(row.profit);
      const label = lines[i].querySelector("[data-line-profit]");
      if (label) label.textContent = `Profit on this item: ${formatBDT(row.profit)}`;
    });
    set("[data-margin=cost]", counted ? formatBDT(cost) : "—");
    set("[data-margin=profit]", counted ? formatBDT(profit) : "—");
    set("[data-margin=pct]", counted && sales > 0 ? `${((profit / sales) * 100).toFixed(1)}%` : "—");
  }

  const reprice = debounce(async () => {
    const lines = activeLines();
    try {
      const data = await fetchJSON(root.dataset.priceUrl, {
        method: "POST",
        body: { customer_id: root.dataset.customer, lines: lines.map(lineData) },
      });
      errorBox.hidden = true;
      ["subtotal", "discount_total", "vat_amount", "total"].forEach((key) => {
        set(`[data-total="${key}"]`, formatBDT(data[key]));
      });
      const rate = Number(data.vat_rate || 0);
      root.querySelector("[data-vat-switch]")?.classList.toggle("is-on", Boolean(data.vat_applies));
      set("[data-vat-label]", data.vat_applies ? `VAT ${rate % 1 ? rate : rate.toFixed(0)}%` : "VAT off");
      lines.forEach((line, i) => {
        line.querySelector("[data-line-total]").textContent = formatBDT(data.lines[i].line_total);
        const profit = line.querySelector("[data-line-profit]");
        if (profit) profit.textContent = "";
      });
      updateMargin(lines, data.lines);
      grandTotal = Number(data.total);
      updateBalance();
      if (data.warnings.length) {
        errorBox.textContent = "A traveller's passport expires within the warning window.";
        errorBox.hidden = false;
      }
    } catch (err) {
      errorBox.textContent = err.message || "Could not calculate totals.";
      errorBox.hidden = false;
    }
  }, 300);

  function wire(line, { open = false } = {}) {
    syncType(line);
    const toggle = line.querySelector("[data-toggle-details]");
    toggle.hidden = false;
    toggle.addEventListener("click", () => setDetails(line, toggle.getAttribute("aria-expanded") !== "true"));
    setDetails(line, open || line.classList.contains("inv-item--error"));
    line.querySelector("select[name$=service_type]").addEventListener("change", () => {
      syncType(line);
      reprice();
    });
    const remove = line.querySelector("[name$=DELETE]");
    remove?.addEventListener("change", () => line.classList.toggle("inv-item--removed", remove.checked));
    if (remove?.checked) line.classList.add("inv-item--removed");
    const item = line.querySelector("select[name$=service_item]");
    item?.addEventListener("change", () => {
      const found = catalogue.find((s) => String(s.id) === item.value);
      if (!found) return;
      line.querySelector("select[name$=service_type]").value = found.type;
      const description = line.querySelector("[name$=description]");
      if (!description.value) description.value = found.name;
      if (found.price) line.querySelector("[name$=unit_price]").value = found.price;
      if (found.vendor) {
        const vendor = line.querySelector("select[name$=vendor]");
        if (vendor) vendor.value = found.vendor;
      }
      syncType(line);
      reprice();
    });
    line.addEventListener("input", reprice);
    line.addEventListener("change", reprice);
  }

  // A new item opens with its booking details showing; a saved draft's items start folded.
  list.querySelectorAll("[data-line]").forEach((line) => {
    wire(line, { open: !line.querySelector("[name$=-id]")?.value });
  });
  if (template && total && addButton) {
    addButton.hidden = false;
    addButton.addEventListener("click", () => {
      const index = Number(total.value);
      const html = template.innerHTML.replace(/__prefix__/g, String(index));
      list.insertAdjacentHTML("beforeend", html);
      total.value = String(index + 1);
      const line = list.lastElementChild;
      wire(line, { open: true });
      renumber();
      line.querySelector("select")?.focus();
    });
  }

  // Another customer picked in the Bill to dropdown: their travellers fill every item's
  // Travellers list, their balance replaces the facts under the dropdown, totals are recalculated.
  async function switchCustomer(customerId) {
    root.dataset.customer = customerId;
    const url = customerId ? `${window.location.pathname}?customer=${customerId}` : window.location.pathname;
    window.history.replaceState(null, "", url);
    let travellers = [];
    if (customerId && root.dataset.travellersUrl) {
      try {
        const data = await fetchJSON(root.dataset.travellersUrl.replace(/[0-9a-f-]{36}/, customerId));
        travellers = data.travellers;
      } catch {
        travellers = [];
      }
    }
    const fill = (select) => select.replaceChildren(...travellers.map((t) => new Option(t.name, t.id)));
    root.querySelectorAll("select[name$=travellers]").forEach(fill);
    template?.content.querySelectorAll("select[name$=travellers]").forEach(fill);
    const facts = root.querySelector("[data-bill-facts]");
    if (facts) {
      try {
        const doc = new DOMParser().parseFromString(await fetchHTML(url), "text/html");
        const fresh = doc.querySelector("[data-bill-facts]");
        if (fresh) facts.replaceWith(fresh);
      } catch {
        // The facts are a convenience; the invoice still saves without them.
      }
    }
    reprice();
  }
  const customerSelect = root.querySelector("select[name=customer]");
  customerSelect?.addEventListener("change", () => switchCustomer(customerSelect.value));

  root.querySelectorAll("[name=pay_method]").forEach((radio) =>
    radio.addEventListener("change", () => {
      const hint = REFERENCE_HINTS[radio.value];
      if (hint && payReference) {
        payReference.placeholder = hint[1];
        if (payReferenceLabel) payReferenceLabel.textContent = hint[0];
      }
      updateBalance();
    }),
  );
  const checked = root.querySelector("[name=pay_method]:checked");
  if (checked && payReference) payReference.placeholder = REFERENCE_HINTS[checked.value]?.[1] || "";
  payAmount?.addEventListener("input", updateBalance);
  reprice();
}
