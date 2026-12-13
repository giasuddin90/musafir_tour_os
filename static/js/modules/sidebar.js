// Desktop sidebar: collapse to an icon rail and remember the choice in a cookie,
// so the server renders the same state on the next page (no flash on load).
// Also keeps the menu's scroll position across page loads, so a link far down the
// long menu stays in view after it is clicked.
const COOKIE = "mf_sidebar";
const COLLAPSED = "app-shell--collapsed";
const SCROLL_KEY = "mf_sidebar_scroll";

function keepScroll(shell) {
  const menu = shell.querySelector(".app-sidebar");
  if (!menu) return;
  const saved = Number(sessionStorage.getItem(SCROLL_KEY));
  if (saved > 0) menu.scrollTop = saved;
  // Arrived from a link outside the menu: still show the current page's item.
  const active = menu.querySelector(".app-nav__link--active, .app-nav__sublink--active");
  if (active) {
    const box = menu.getBoundingClientRect();
    const item = active.getBoundingClientRect();
    // Scroll only the menu, never the page behind it.
    if (item.top < box.top || item.bottom > box.bottom) {
      menu.scrollTop += item.top - box.top - (box.height - item.height) / 2;
    }
  }
  window.addEventListener("pagehide", () => {
    sessionStorage.setItem(SCROLL_KEY, String(menu.scrollTop));
  });
}

function remember(collapsed) {
  const value = collapsed ? "collapsed" : "expanded";
  document.cookie = `${COOKIE}=${value}; path=/; max-age=31536000; SameSite=Lax`;
}

export function init(shell) {
  keepScroll(shell);
  const toggle = document.querySelector("[data-sidebar-toggle]");
  if (!toggle) return;
  const label = toggle.querySelector("[data-sidebar-toggle-label]");
  const links = shell.querySelectorAll(".app-nav__link, .app-nav__sublink");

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
