// Entry point. Loads only the modules a page asks for via data-module="name other".
// JavaScript only enhances pages; every form and link also works without it (Constitution III).
const KNOWN_MODULES = new Set([
  "print",
  "notifications",
  "kanban",
  "search",
  "invoice",
  "line-actions",
  "timeline",
  "inbox",
  "expense",
  "sidebar",
  "sign-in",
  "cursor-glow",
  "menu",
  "report-picker",
  "role-matrix",
  "lead-split",
  "followup-when",
  "show-more",
  "option-filter",
  "auto-submit",
  "doc-expiry",
  "file-drop",
]);

const requested = new Set();
document.querySelectorAll("[data-module]").forEach((el) => {
  el.dataset.module.split(/\s+/).filter(Boolean).forEach((name) => requested.add(name));
});

requested.forEach((name) => {
  if (!KNOWN_MODULES.has(name)) {
    console.warn(`Unknown module: ${name}`);
    return;
  }
  import(`./modules/${name}.js`)
    .then((mod) => {
      document.querySelectorAll(`[data-module~="${name}"]`).forEach((root) => mod.init(root));
    })
    .catch((err) => console.error(`Module ${name} failed to load`, err));
});
