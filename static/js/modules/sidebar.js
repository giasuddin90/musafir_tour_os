// Desktop sidebar: collapse to an icon rail and remember the choice in a cookie,
// so the server renders the same state on the next page (no flash on load).
const COOKIE = "mf_sidebar";
const COLLAPSED = "app-shell--collapsed";

function remember(collapsed) {
  const value = collapsed ? "collapsed" : "expanded";
  document.cookie = `${COOKIE}=${value}; path=/; max-age=31536000; SameSite=Lax`;
}

export function init(shell) {
  const toggle = document.querySelector("[data-sidebar-toggle]");
  if (!toggle) return;
  const label = toggle.querySelector("[data-sidebar-toggle-label]");
  const links = shell.querySelectorAll(".app-nav__link");

  const render = () => {
    const collapsed = shell.classList.contains(COLLAPSED);
    const text = collapsed ? toggle.dataset.labelExpand : toggle.dataset.labelCollapse;
    toggle.setAttribute("aria-expanded", String(!collapsed));
    toggle.title = text;
    if (label) label.textContent = text;
    // Icon-only links need a hover hint; drop it again when labels are visible.
    links.forEach((link) => {
      const name = link.querySelector(".app-nav__text");
      if (collapsed && name) link.title = name.textContent.trim();
      else link.removeAttribute("title");
    });
  };

  toggle.addEventListener("click", () => {
    const collapsed = shell.classList.toggle(COLLAPSED);
    remember(collapsed);
    render();
  });

  toggle.hidden = false;
  render();
}
