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
    const suffix = badge.dataset.badgeSuffix;
    badge.textContent = suffix ? `${total} ${suffix}` : String(total);
    badge.hidden = total === 0;
  });
}

function messageNode(m) {
  const bubble = el("div", { className: "msg__bubble" }, [
    m.internal ? el("div", { className: "msg__label", text: "Internal note" }) : null,
    m.deleted_by_customer ? el("div", { className: "msg__flag msg__flag--danger", text: "Deleted by customer" }) : null,
    m.body ? el("div", { className: "msg__body", text: m.body }) : null,
    ...m.attachments.map((a) =>
      el("div", { className: "msg__attachment" }, [
        el("span", { className: "msg__file" }, [
          a.url ? el("a", { href: a.url, text: a.name }) : el("span", { text: "Downloading…" }),
        ]),
      ]),
    ),
  ]);
  const meta = el("div", { className: "msg__meta" }, [
    el("time", { datetime: m.at, text: timeAgo(m.at) }),
    el("span", { className: "msg__author", text: m.author }),
    m.edited ? el("span", { text: "Edited" }) : null,
    m.direction === "OUTBOUND" && m.status
      ? el("span", { className: "msg__status", dataset: { status: "" } }, [
          el("span", { className: `badge mf-status mf-status--${m.status.toLowerCase()}`, text: m.status }),
        ])
      : null,
    m.error ? el("span", { className: "text-danger", text: m.error }) : null,
  ]);
  const cls = `msg msg--${m.direction.toLowerCase()}${m.internal ? " msg--note" : ""}`;
  return el("li", { className: cls, dataset: { messageId: String(m.id) } }, [bubble, meta]);
}

// Same wording as the server's `chat_time` filter: 08:42 today, "Yesterday", then "20 Nov".
function chatTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const today = new Date();
  const startOf = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const days = Math.round((startOf(today) - startOf(d)) / 86400000);
  if (days <= 0) return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
  if (days === 1) return "Yesterday";
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

function initials(name) {
  const letters = (name || "")
    .split(/\s+/)
    .filter((w) => w && /\p{L}/u.test(w[0]))
    .slice(0, 2)
    .map((w) => w[0].toUpperCase())
    .join("");
  return letters || "#";
}

function conversationRow(c, root) {
  const wa = c.channel === "WHATSAPP";
  const tone = wa ? "success" : "info";
  const active = root.dataset.active === c.id;
  const href = root.dataset.filterQs ? `${c.url}?${root.dataset.filterQs}` : c.url;
  const link = el(
    "a",
    {
      className: `mf-row${c.unread ? " inbox-row--unread" : ""}${active ? " mf-row--active" : ""}`,
      href,
      "aria-current": active ? "page" : null,
    },
    [
      el("span", { className: `mf-avatar mf-avatar--${tone}`, "aria-hidden": "true", text: initials(c.contact_name) }),
      el("span", { className: "mf-row__main" }, [
        el("span", { className: "mf-row__top" }, [
          el("span", { className: "mf-row__name", text: c.contact_name }),
          el("time", { className: "mf-row__aside", datetime: c.last_message_at || "", text: chatTime(c.last_message_at) }),
        ]),
        el("span", { className: "mf-row__top" }, [
          el("span", { className: "mf-row__sub", text: c.last_message || "Attachment" }),
          c.unread ? el("span", { className: "inbox-row__count", dataset: { unread: "" }, text: String(c.unread) }) : null,
        ]),
        el("span", { className: "mf-row__tags" }, [
          el("span", { className: `mf-chip mf-chip--${tone}` }, [
            el("i", { className: `bi bi-${wa ? "whatsapp" : "messenger"}`, "aria-hidden": "true" }),
            wa ? "WhatsApp" : "Messenger",
          ]),
          el("span", { text: c.lead_stage ? c.lead_stage.charAt(0) + c.lead_stage.slice(1).toLowerCase().replace(/_/g, " ") : "No lead yet" }),
          c.owner ? null : el("span", { className: "mf-chip mf-chip--warning", text: "Unassigned" }),
        ]),
      ]),
    ],
  );
  return el("li", { className: "inbox-row", dataset: { conversation: c.id } }, [link]);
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
        const row = conversationRow(c, root);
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

  const thread = root.querySelector("[data-thread]");
  if (thread) thread.scrollTop = thread.scrollHeight;
  const attach = root.querySelector("[data-attach]");
  const attachName = root.querySelector("[data-attach-name]");
  if (attach && attachName) {
    attach.addEventListener("change", () => {
      const file = attach.files[0];
      attachName.hidden = !file;
      attachName.textContent = file ? `Attached: ${file.name}` : "";
    });
  }

  function append(messages) {
    messages.forEach((m) => {
      if (list.querySelector(`[data-message-id="${m.id}"]`)) return;
      list.querySelector(".js-empty")?.remove();
      list.append(messageNode(m));
      lastId = Math.max(lastId, m.id);
    });
    if (messages.length && thread) thread.scrollTop = thread.scrollHeight;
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
      if (attachName) attachName.hidden = true;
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
