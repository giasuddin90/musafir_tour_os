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
  "customer-select",
  "followup-when",
  "show-more",
  "option-filter",
  "auto-submit",
  "doc-expiry",
  "file-drop",
  "date-field",
  "chart",
  "row-link",
  "pagination",
]);

// Modules that enhance an element type wherever it appears, without a data-module attribute:
// every date input gets the date field (one picker for the whole app, nothing to forget).
const AUTO_MODULES = { "date-field": 'input[type="date"]' };

// The elements under `scope` (and `scope` itself) that ask for module `name`.
function rootsFor(scope, name) {
  const selector = AUTO_MODULES[name] || `[data-module~="${name}"]`;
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

  Object.entries(AUTO_MODULES).forEach(([name, selector]) => {
    if (scope.querySelector(selector) || (scope instanceof Element && scope.matches(selector))) {
      requested.add(name);
    }
  });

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
