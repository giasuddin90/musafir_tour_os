// Previous / Next keep the pager where it was on screen: the next page loads with the pager at
// the same height under the pointer, with no jump to the top and no scrolling down to it.
// Before leaving, the pager's distance from the top of the window is saved per list (its page
// parameter); the next page puts that pager back at the same distance. Without JavaScript the
// links still work, and an `#anchor` on them lands on the list instead of the top of the page.
const KEY = "mf_pager_spot";

function place(nav, offset) {
  const top = window.scrollY + nav.getBoundingClientRect().top - offset;
  // "instant": Bootstrap's smooth scrolling would show the page sliding down from the top.
  window.scrollTo({ top: Math.max(top, 0), behavior: "instant" });
}

function restore(nav) {
  let saved;
  try {
    saved = JSON.parse(sessionStorage.getItem(KEY) || "null");
  } catch {
    saved = null;
  }
  if (!saved || saved.path !== window.location.pathname || saved.param !== nav.dataset.pageParam) {
    return;
  }
  sessionStorage.removeItem(KEY);
  place(nav, saved.offset);
  // Charts and images above draw after the page loads and push the pager down: hold it in its
  // spot while the layout settles, until the reader scrolls or a couple of seconds pass.
  const hold = new ResizeObserver(() => place(nav, saved.offset));
  hold.observe(document.body);
  const stop = () => {
    hold.disconnect();
    ["wheel", "touchstart", "keydown"].forEach((type) => window.removeEventListener(type, stop));
  };
  ["wheel", "touchstart", "keydown"].forEach((type) =>
    window.addEventListener(type, stop, { passive: true }),
  );
  window.setTimeout(stop, 2000);
}

export function init(nav) {
  restore(nav);
  nav.addEventListener("click", (event) => {
    const link = event.target.closest("a.page-link");
    if (!link || event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
    event.preventDefault();
    sessionStorage.setItem(
      KEY,
      JSON.stringify({
        path: window.location.pathname,
        param: nav.dataset.pageParam,
        offset: nav.getBoundingClientRect().top,
      }),
    );
    // Drop the #anchor: the saved spot places the page, an anchor would jump it again.
    const url = new URL(link.href);
    url.hash = "";
    window.location.assign(url.href);
  });
}
