// Submits a GET form as soon as one of its `data-auto-submit` controls changes (the customer
// list's sort). The control may sit outside its form (`form="…"`), so it submits `control.form`.
// Without JavaScript the form's own submit button does the same.

export function init(root) {
  root.querySelectorAll("[data-auto-submit]").forEach((control) => {
    control.addEventListener("change", () => control.form?.requestSubmit());
  });
}
