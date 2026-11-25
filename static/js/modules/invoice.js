// Invoice screen: add lines from a <template>, show only the detail fields of each line's type,
// fill defaults from the service list, live totals via invoice-price. Payment form: duplicate check.
import { fetchJSON } from "../utils/api.js";
import { debounce, formatBDT } from "../utils/dom.js";

function initPaymentForm(root) {
  const url = root.dataset.duplicateUrl;
  const box = root.querySelector("[data-duplicate-result]");
  const method = root.querySelector("[name=method]");
  const reference = root.querySelector("[name=reference]");
  if (!url || !box || !method || !reference) return;
  const check = debounce(async () => {
    if (!reference.value.trim()) {
      box.hidden = true;
      return;
    }
    try {
      const data = await fetchJSON(`${url}?method=${encodeURIComponent(method.value)}&reference=${encodeURIComponent(reference.value.trim())}`);
      box.hidden = !data.duplicate;
      if (data.duplicate) box.textContent = `Possible duplicate: ${data.payment.number} (${formatBDT(data.payment.amount)}, ${data.payment.date}).`;
    } catch {
      box.hidden = true;
    }
  }, 400);
  reference.addEventListener("input", check);
  method.addEventListener("change", check);
}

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

  const reprice = debounce(async () => {
    const lines = Array.from(list.querySelectorAll("[data-line]")).filter((l) => !l.querySelector("[name$=DELETE]")?.checked);
    try {
      const data = await fetchJSON(root.dataset.priceUrl, {
        method: "POST",
        body: { customer_id: root.dataset.customer, lines: lines.map(lineData) },
      });
      errorBox.hidden = true;
      ["subtotal", "discount_total", "vat_amount", "total"].forEach((key) => {
        root.querySelector(`[data-total="${key}"]`).textContent = formatBDT(data[key]);
      });
      lines.forEach((line, i) => {
        const row = data.lines[i];
        const label = line.querySelector("[data-line-total]");
        label.textContent = `Line: ${formatBDT(row.line_total)}${row.profit !== undefined && row.profit !== null ? ` · Profit ${formatBDT(row.profit)}` : ""}`;
      });
      if (data.warnings.length) {
        errorBox.textContent = "A traveller's passport expires within the warning window.";
        errorBox.hidden = false;
      }
    } catch (err) {
      errorBox.textContent = err.message || "Could not calculate totals.";
      errorBox.hidden = false;
    }
  }, 300);

  function wire(line) {
    syncType(line);
    line.querySelector("select[name$=service_type]").addEventListener("change", () => {
      syncType(line);
      reprice();
    });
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

  list.querySelectorAll("[data-line]").forEach(wire);
  if (template && total && addButton) {
    addButton.hidden = false;
    addButton.addEventListener("click", () => {
      const index = Number(total.value);
      const html = template.innerHTML.replace(/__prefix__/g, String(index));
      list.insertAdjacentHTML("beforeend", html);
      total.value = String(index + 1);
      const line = list.lastElementChild;
      wire(line);
      renumber();
      line.querySelector("select")?.focus();
    });
  }
  reprice();
}
