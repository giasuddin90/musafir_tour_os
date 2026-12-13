// Long card lists (a lead's activity): cut to a set height with a fade and a "View more" button
// that opens the rest. Without JavaScript the whole list shows and the button stays hidden.
// A list that already fits is left alone. Opening the page at the card's #id (the list panel's
// "View all activity" link) opens it.

export function init(root) {
  const body = root.querySelector(".mf-clamp__body");
  const foot = root.querySelector(".mf-clamp__foot");
  const toggle = foot?.querySelector("button");
  if (!body || !toggle) return;
  const label = toggle.querySelector("span");
  const icon = toggle.querySelector(".bi");
  const moreLabel = label.textContent;
  const lessLabel = toggle.dataset.lessLabel || moreLabel;

  const setOpen = (open) => {
    root.classList.toggle("mf-clamp--collapsed", !open);
    toggle.setAttribute("aria-expanded", String(open));
    label.textContent = open ? lessLabel : moreLabel;
    icon?.classList.toggle("bi-chevron-up", open);
    icon?.classList.toggle("bi-chevron-down", !open);
  };

  root.classList.add("mf-clamp--collapsed");
  if (body.scrollHeight <= body.clientHeight) {
    root.classList.remove("mf-clamp--collapsed");
    return;
  }
  foot.hidden = false;
  const targeted = () => root.id && window.location.hash === `#${root.id}`;
  setOpen(targeted());

  toggle.addEventListener("click", () => {
    const open = toggle.getAttribute("aria-expanded") !== "true";
    setOpen(open);
    // Closing a long list would leave the reader far below the card: bring it back into view.
    if (!open) root.scrollIntoView({ block: "nearest" });
  });
  window.addEventListener("hashchange", () => {
    if (targeted()) setOpen(true);
  });
}
