// Sign-in form: show/hide password, Caps Lock warning and a busy state on submit.
// Without JavaScript the form is a plain email + password form that posts normally.
import { qs } from "../utils/dom.js";

function initPasswordToggle(root) {
  const toggle = qs("[data-password-toggle]", root);
  if (!toggle) return;
  const input = document.getElementById(toggle.getAttribute("aria-controls"));
  if (!input) return;
  const icon = qs(".bi", toggle);
  toggle.hidden = false;
  toggle.addEventListener("click", () => {
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    toggle.setAttribute("aria-pressed", String(show));
    toggle.setAttribute("aria-label", show ? toggle.dataset.labelHide : toggle.dataset.labelShow);
    toggle.title = toggle.getAttribute("aria-label");
    icon?.classList.toggle("bi-eye", !show);
    icon?.classList.toggle("bi-eye-slash", show);
    input.focus();
  });
  toggle.title = toggle.getAttribute("aria-label");
}

function initCapsWarning(root) {
  const warning = qs("[data-caps-warning]", root);
  const input = qs('input[type="password"]', root);
  if (!warning || !input) return;
  const check = (event) => {
    if (typeof event.getModifierState !== "function") return;
    warning.hidden = !event.getModifierState("CapsLock");
  };
  input.addEventListener("keydown", check);
  input.addEventListener("keyup", check);
  input.addEventListener("blur", () => {
    warning.hidden = true;
  });
}

function initBusyState(root) {
  const form = qs("[data-sign-in-form]", root);
  const button = qs("[data-sign-in-submit]", root);
  if (!form || !button) return;
  const spinner = qs("[data-sign-in-spinner]", button);
  const label = qs("[data-sign-in-label]", button);
  const idleText = label ? label.textContent : "";

  const setBusy = (busy) => {
    button.disabled = busy;
    button.setAttribute("aria-busy", String(busy));
    if (spinner) spinner.hidden = !busy;
    if (label) label.textContent = busy ? label.dataset.busyLabel : idleText;
  };

  form.addEventListener("submit", (event) => {
    if (button.disabled) {
      event.preventDefault();
      return;
    }
    setBusy(true);
  });
  // Coming back with the browser's Back button restores the page from cache: reset it.
  window.addEventListener("pageshow", () => setBusy(false));
}

export function init(root) {
  initPasswordToggle(root);
  initCapsWarning(root);
  initBusyState(root);
}
