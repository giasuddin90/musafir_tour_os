// Customer dropdown with search (invoice "Bill to"). The <select> lists recent customers and works
// on its own; this turns it into a combobox: focus shows the recent ones, typing 2+ characters
// searches every customer in scope (/api/customers/search/), the arrow keys and Enter pick, and the
// last option adds a new customer. The chosen id goes back into the hidden <select>, which fires
// "change" so the invoice form can load that customer's travellers and balance.
import { fetchJSON } from "../utils/api.js";
import { debounce, el } from "../utils/dom.js";

export function init(select) {
  const searchUrl = select.dataset.searchUrl;
  if (!searchUrl || !select.id) return;

  const id = select.id;
  const listId = `${id}-list`;
  const recent = Array.from(select.options)
    .filter((option) => option.value)
    .map((option) => ({ id: option.value, name: option.textContent.trim(), sub: option.dataset.sub || "" }));

  const input = el("input", {
    type: "text",
    id,
    className: "form-select",
    role: "combobox",
    autocomplete: "off",
    placeholder: select.dataset.placeholder || "",
    "aria-autocomplete": "list",
    "aria-expanded": "false",
    "aria-controls": listId,
    "aria-describedby": select.getAttribute("aria-describedby"),
    "aria-invalid": select.classList.contains("is-invalid") ? "true" : null,
  });
  if (select.classList.contains("is-invalid")) input.classList.add("is-invalid");
  const list = el("ul", { id: listId, className: "inv-combo__list", role: "listbox", hidden: true });
  const wrap = el("div", { className: "inv-combo" }, [input, list]);

  // The label now points at the search box; the server still checks a customer was chosen.
  select.id = `${id}-native`;
  select.hidden = true;
  select.required = false;
  select.tabIndex = -1;
  select.after(wrap);

  const chosenName = () => (select.value ? select.selectedOptions[0].textContent.trim() : "");
  input.value = chosenName();

  let items = [];
  let active = -1;
  let pending = null;

  function option(item, index) {
    const node = el("li", {
      id: `${listId}-${index}`,
      role: "option",
      className: item.newCustomer ? "inv-combo__option inv-combo__option--new" : "inv-combo__option",
      "aria-selected": "false",
      dataset: { index: String(index) },
    });
    if (item.newCustomer) {
      node.append(el("i", { className: "bi bi-person-plus", "aria-hidden": "true" }), item.name);
    } else {
      node.append(el("span", { className: "inv-combo__name", text: item.name }));
      if (item.sub) node.append(el("span", { className: "inv-combo__sub", text: item.sub }));
    }
    return node;
  }

  function show(found, { heading = "", status = "" } = {}) {
    const q = input.value.trim();
    items = found.slice();
    if (select.dataset.newUrl) {
      const label = q && q !== chosenName() ? `Add “${q}” as a new customer` : "Add a new customer";
      items.push({ newCustomer: true, name: label, q: q === chosenName() ? "" : q });
    }
    const nodes = [];
    if (heading) nodes.push(el("li", { className: "inv-combo__group", role: "presentation", text: heading }));
    if (status) nodes.push(el("li", { className: "inv-combo__status", role: "presentation", text: status }));
    items.forEach((item, i) => nodes.push(option(item, i)));
    list.replaceChildren(...nodes);
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    setActive(found.length ? 0 : -1);
  }

  function close() {
    list.hidden = true;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
    active = -1;
  }

  function setActive(index) {
    active = index;
    list.querySelectorAll("[role=option]").forEach((node) => {
      const on = Number(node.dataset.index) === index;
      node.setAttribute("aria-selected", String(on));
      if (on) node.scrollIntoView({ block: "nearest" });
    });
    if (index >= 0) input.setAttribute("aria-activedescendant", `${listId}-${index}`);
    else input.removeAttribute("aria-activedescendant");
  }

  function choose(item) {
    if (item.newCustomer) {
      const url = new URL(select.dataset.newUrl, window.location.origin);
      if (item.q) url.searchParams.set(/\d{6,}/.test(item.q.replace(/\D/g, "")) ? "phone" : "name", item.q);
      window.location.assign(url.toString());
      return;
    }
    if (!Array.from(select.options).some((o) => o.value === item.id)) {
      const added = new Option(item.name, item.id);
      if (item.sub) added.dataset.sub = item.sub;
      select.add(added);
    }
    const changed = select.value !== item.id;
    select.value = item.id;
    input.value = item.name;
    input.classList.remove("is-invalid");
    input.removeAttribute("aria-invalid");
    close();
    if (changed) select.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function showRecent() {
    const q = input.value.trim().toLowerCase();
    const filtering = q && q !== chosenName().toLowerCase();
    const found = filtering ? recent.filter((c) => c.name.toLowerCase().includes(q)) : recent;
    show(found, { heading: "Recent customers", status: found.length ? "" : "No recent customer matches." });
  }

  const search = debounce(async () => {
    const q = input.value.trim();
    if (q.length < 2 || q === chosenName()) {
      showRecent();
      return;
    }
    if (pending) pending.abort();
    pending = new AbortController();
    try {
      const data = await fetchJSON(`${searchUrl}?q=${encodeURIComponent(q)}`, { signal: pending.signal });
      if (input.value.trim() !== q) return;
      const found = data.results.map((c) => ({ id: c.id, name: c.name, sub: c.phone || "" }));
      show(found, { status: found.length ? "" : `No customer matches “${q}”.` });
    } catch (err) {
      if (err.name === "AbortError") return;
      showRecent(); // no search access or a network error: the recent list still works
    }
  }, 250);

  input.addEventListener("focus", () => {
    input.select();
    showRecent();
  });
  input.addEventListener("input", () => {
    if (input.value.trim().length >= 2) {
      show([], { status: "Searching…" });
    }
    search();
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (list.hidden) {
        showRecent();
        return;
      }
      const step = event.key === "ArrowDown" ? 1 : -1;
      setActive(Math.min(Math.max(active + step, 0), items.length - 1));
    } else if (event.key === "Enter" && !list.hidden) {
      event.preventDefault(); // pick, don't submit the invoice
      if (items[active]) choose(items[active]);
    } else if (event.key === "Escape" && !list.hidden) {
      event.preventDefault();
      input.value = chosenName();
      close();
    }
  });
  // Pick with the pointer before the box loses focus.
  list.addEventListener("mousedown", (event) => {
    event.preventDefault();
    const node = event.target.closest("[role=option]");
    if (node) choose(items[Number(node.dataset.index)]);
  });
  input.addEventListener("blur", () => {
    if (!input.value.trim() && select.value) {
      select.value = "";
      select.dispatchEvent(new Event("change", { bubbles: true }));
    }
    input.value = chosenName();
    close();
  });
}
