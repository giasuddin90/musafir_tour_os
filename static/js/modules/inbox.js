// Conversations inbox: short polling (15 s list, 5 s conversation), paused on hidden tabs,
// 60 s back-off after errors, optimistic replies and presence (research R25, contracts/ajax.md).
import { fetchJSON } from "../utils/api.js";
import { el, timeAgo } from "../utils/dom.js";

const LIST_MS = 15000;
const CONV_MS = 5000;
const BACKOFF_MS = 60000;

function poller(fn, interval) {
  let timer = null;
  let delay = interval;
  async function tick() {
    if (document.hidden) {
      timer = setTimeout(tick, interval);
      return;
    }
    try {
      await fn();
      delay = interval;
    } catch {
      delay = BACKOFF_MS;
    }
    timer = setTimeout(tick, delay);
  }
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) {
      clearTimeout(timer);
      tick();
    }
  });
  timer = setTimeout(tick, interval);
}

function show(root, selector, visible) {
  const node = root.querySelector(selector);
  if (node) node.hidden = !visible;
}

function updateBadge(total) {
  document.querySelectorAll("[data-inbox-badge]").forEach((badge) => {
    badge.textContent = String(total);
    badge.hidden = total === 0;
  });
}

function messageNode(m) {
  const bubble = el("div", { className: "msg__bubble" }, [
    el("div", { className: "msg__meta" }, [
      el("span", { className: "msg__author", text: m.author }),
      el("span", { className: "badge text-bg-light", text: m.internal ? "Internal note" : m.channel }),
      el("time", { datetime: m.at, text: timeAgo(m.at) }),
    ]),
    m.deleted_by_customer ? el("div", { className: "small text-danger", text: "Deleted by customer" }) : null,
    m.edited ? el("div", { className: "small text-body-secondary", text: "Edited" }) : null,
    el("div", { className: "msg__body", text: m.body }),
    ...m.attachments.map((a) =>
      el("div", { className: "msg__attachment" }, [
        a.url ? el("a", { href: a.url, text: a.name }) : el("span", { className: "small", text: "Downloading…" }),
      ]),
    ),
    m.direction === "OUTBOUND" && m.status
      ? el("div", { className: "msg__status", dataset: { status: "" } }, [
          el("span", { className: `badge mf-status mf-status--${m.status.toLowerCase()}`, text: m.status }),
          m.error ? el("span", { className: "small text-danger", text: ` ${m.error}` }) : null,
        ])
      : null,
  ]);
  const cls = `msg msg--${m.direction.toLowerCase()}${m.internal ? " msg--note" : ""}`;
  return el("li", { className: cls, dataset: { messageId: String(m.id) } }, [bubble]);
}

function initList(root) {
  const list = root.querySelector("[data-inbox-list]");
  let since = root.dataset.since;
  const params = new URLSearchParams(window.location.search);
  poller(async () => {
    params.set("since", since);
    show(root, ".js-error", false);
    try {
      const data = await fetchJSON(`${root.dataset.pollUrl}?${params.toString()}`);
      since = data.now;
      updateBadge(data.unread_total);
      data.conversations.reverse().forEach((c) => {
        const old = list.querySelector(`[data-conversation="${c.id}"]`);
        if (old) old.remove();
        list.querySelector(".js-empty")?.remove();
        const row = el("li", { className: `inbox-row${c.unread ? " inbox-row--unread" : ""}`, dataset: { conversation: c.id } }, [
          el("a", { className: "inbox-row__link", href: c.url }, [
            el("span", { className: "inbox-row__channel", text: c.channel === "WHATSAPP" ? "WA" : "FB" }),
            el("span", { className: "inbox-row__main" }, [
              el("span", { className: "inbox-row__name", text: c.contact_name }),
              el("span", { className: "inbox-row__preview", text: c.last_message }),
            ]),
            el("span", { className: "inbox-row__side" }, [
              el("time", { datetime: c.last_message_at, text: c.last_message_at ? timeAgo(c.last_message_at) : "" }),
              c.unread ? el("span", { className: "badge rounded-pill app-nav__badge", text: String(c.unread) }) : null,
              c.owner ? null : el("span", { className: "badge text-bg-warning", text: "Unassigned" }),
            ]),
          ]),
        ]);
        list.prepend(row);
      });
    } catch (err) {
      show(root, ".js-error", true);
      throw err;
    }
  }, LIST_MS);
}

function initConversation(root) {
  const list = root.querySelector("[data-message-list]");
  const presenceBox = root.querySelector(".js-presence");
  let lastId = Number(root.dataset.lastId || 0);
  let statusSince = root.dataset.statusSince;

  function append(messages) {
    messages.forEach((m) => {
      if (list.querySelector(`[data-message-id="${m.id}"]`)) return;
      list.querySelector(".js-empty")?.remove();
      list.append(messageNode(m));
      lastId = Math.max(lastId, m.id);
    });
    if (messages.length) list.lastElementChild?.scrollIntoView({ block: "nearest" });
  }

  poller(async () => {
    show(root, ".js-error", false);
    try {
      const data = await fetchJSON(`${root.dataset.pollUrl}?after=${lastId}&status_since=${encodeURIComponent(statusSince)}`);
      statusSince = data.now;
      append(data.messages);
      data.statuses.forEach((s) => {
        const node = list.querySelector(`[data-message-id="${s.id}"] [data-status] .badge`);
        if (node && s.status) {
          node.textContent = s.status;
          node.className = `badge mf-status mf-status--${s.status.toLowerCase()}`;
        }
      });
      const others = data.presence || [];
      presenceBox.hidden = others.length === 0;
      presenceBox.textContent = others.map((p) => `${p.name} is ${p.typing ? "typing" : "viewing"}`).join(" · ");
    } catch (err) {
      show(root, ".js-error", true);
      throw err;
    }
  }, CONV_MS);

  const sendPresence = (typing) =>
    fetchJSON(root.dataset.presenceUrl, { method: "POST", body: { typing } }).catch(() => {});
  sendPresence(false);
  setInterval(() => !document.hidden && sendPresence(false), 10000);

  const form = root.querySelector("[data-reply-form]");
  if (!form) return;
  const textarea = form.querySelector("textarea");
  if (textarea) {
    let typingTimer;
    textarea.addEventListener("input", () => {
      clearTimeout(typingTimer);
      sendPresence(true);
      typingTimer = setTimeout(() => sendPresence(false), 4000);
    });
  }
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const errorBox = form.querySelector(".js-reply-error");
    errorBox.hidden = true;
    const body = new FormData(form);
    const button = form.querySelector("button[type=submit]");
    button.disabled = true;
    try {
      const data = await fetchJSON(root.dataset.replyUrl, { method: "POST", body });
      append([data.message]);
      form.reset();
    } catch (err) {
      errorBox.textContent = err.message || "The reply could not be sent.";
      errorBox.hidden = false;
    } finally {
      button.disabled = false;
    }
  });
}

function initBadge(root) {
  if (document.querySelector('[data-module~="inbox"][data-mode="list"]')) return;
  poller(async () => {
    const data = await fetchJSON(`${root.dataset.pollUrl}?since=${encodeURIComponent(new Date().toISOString())}`);
    updateBadge(data.unread_total);
  }, LIST_MS);
}

export function init(root) {
  if (root.dataset.mode === "conversation") initConversation(root);
  else if (root.dataset.mode === "badge") initBadge(root);
  else initList(root);
}
