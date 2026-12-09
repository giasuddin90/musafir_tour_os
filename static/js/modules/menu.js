// Action menus (<details class="mf-menu">): close on Escape, outside click, or when another opens.
// Without JavaScript the menu still opens and closes from its summary button.

export function init(menu) {
  const summary = menu.querySelector("summary");

  document.addEventListener("click", (event) => {
    if (menu.open && !menu.contains(event.target)) menu.open = false;
  });

  menu.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && menu.open) {
      menu.open = false;
      summary.focus();
    }
  });

  menu.addEventListener("toggle", () => {
    if (!menu.open) return;
    document.querySelectorAll("details.mf-menu[open]").forEach((other) => {
      if (other !== menu) other.open = false;
    });
  });
}
