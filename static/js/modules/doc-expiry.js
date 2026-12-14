// Upload document: Expiry date shows only for the types that expire (passport, visa, other).
// Without JavaScript the field always shows; the server ignores it for the other types.

export function init(root) {
  const group = root.querySelector("[data-expiring]");
  const expiry = root.querySelector("[data-doc-expiry]");
  if (!group || !expiry) return;
  const expiring = new Set(group.dataset.expiring.split(/\s+/).filter(Boolean));
  const radios = [...group.querySelectorAll('input[type="radio"]')];
  const input = expiry.querySelector("input");

  const refresh = () => {
    const picked = radios.find((radio) => radio.checked);
    const applies = !picked || expiring.has(picked.value);
    expiry.hidden = !applies;
    if (input) input.disabled = !applies;
  };

  radios.forEach((radio) => radio.addEventListener("change", refresh));
  refresh();
}
