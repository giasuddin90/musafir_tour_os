// Topbar bell: unread count + latest notifications, refreshed every minute.
import { fetchJSON, setState } from "../utils/api.js";
import { el, timeAgo } from "../utils/dom.js";

export function init(root) {
  const url = root.dataset.notificationsUrl;
  const badge = root.querySelector("[data-notif-count]");
  const list = root.querySelector("[data-notif-list]");

  async function refresh() {
    setState(list, "loading");
    try {
      const data = await fetchJSON(`${url}?unread=1`);
      list.querySelectorAll(".notif-item").forEach((n) => n.remove());
      badge.textContent = data.unread_count > 99 ? "99+" : String(data.unread_count);
      badge.hidden = data.unread_count === 0;
      if (!data.results.length) {
        setState(list, "empty");
        return;
      }
      setState(list, "ready");
      data.results.forEach((n) => {
        list.append(
          el("a", { className: "notif-item", href: n.url || "#" }, [
            el("div", { text: n.text }),
            el("small", { className: "text-body-secondary", text: timeAgo(n.created_at) }),
          ]),
        );
      });
    } catch {
      setState(list, "error");
    }
  }

  refresh();
  setInterval(() => {
    if (!document.hidden) refresh();
  }, 60000);
}
