// Loads the modules a page asks for via data-module="name other". main.js runs it once for the
// whole page; a module that swaps in fresh markup (customer-split) runs it again on that markup.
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
  "customer-split",
  "followup-when",
  "show-more",
  "option-filter",
  "auto-submit",
  "doc-expiry",
  "file-drop",
]);

// The elements under `scope` (and `scope` itself) that ask for module `name`.
function rootsFor(scope, name) {
  const selector = `[data-module~="${name}"]`;
  const roots = Array.from(scope.querySelectorAll(selector));
  if (scope instanceof Element && scope.matches(selector)) roots.unshift(scope);
  return roots;
}

export function initModules(scope = document) {
  const requested = new Set();
  scope.querySelectorAll("[data-module]").forEach((node) => {
    node.dataset.module.split(/\s+/).filter(Boolean).forEach((name) => requested.add(name));
  });
  if (scope instanceof Element && scope.dataset.module) {
    scope.dataset.module.split(/\s+/).filter(Boolean).forEach((name) => requested.add(name));
  }

  requested.forEach((name) => {
    if (!KNOWN_MODULES.has(name)) {
      console.warn(`Unknown module: ${name}`);
      return;
    }
    import(`../modules/${name}.js`)
      .then((mod) => rootsFor(scope, name).forEach((root) => mod.init(root)))
      .catch((err) => console.error(`Module ${name} failed to load`, err));
  });
}
