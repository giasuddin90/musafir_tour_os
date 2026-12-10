// Conversations inbox: short polling (15 s list, 5 s conversation), paused on hidden tabs,
// 60 s back-off after errors, optimistic replies and presence (research R25, contracts/ajax.md).
import { fetchJSON } from "../utils/api.js";
import { el } from "../utils/dom.js";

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

// Translated labels from the page (`inbox_js_strings()` in messaging/views_inbox.py).
let strings = null;
function t(key) {
  if (!strings) {
    const node = document.getElementById("inbox-strings");
    strings = node ? JSON.parse(node.textContent) : {};
  }
  return strings[key] ?? "";
}

const TZ = "Asia/Dhaka";
const STATUS_ICONS = { QUEUED: "clock", SENT: "check2", FAILED: "x-circle" };

// "2026-12-10" in Dhaka time, so day dividers and "Yesterday" match the server.
function dayKey(d) {
  return d.toLocaleDateString("en-CA", { timeZone: TZ });
}

function daysAgo(d) {
  return Math.round((Date.parse(dayKey(new Date())) - Date.parse(dayKey(d))) / 86400000);
}

function clock(d) {
  return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: TZ });
}

function fullDate(d) {
  const day = d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: TZ });
  return `${day}, ${clock(d)}`;
}

function statusNode(status) {
  const label = t("statuses")[status] || status;
  return [
    el("i", { className: `bi bi-${STATUS_ICONS[status] || "check2-all"}`, "aria-hidden": "true" }),
    el("span", { dataset: { statusLabel: "" }, text: label }),
  ];
}

function setStatus(node, status) {
  node.className = `msg__status msg__status--${status.toLowerCase()}`;
  node.replaceChildren(...statusNode(status));
}

function attachmentNode(a) {
  let file;
  if (a.url && a.kind === "IMAGE") {
    file = el("a", { className: "msg__image-link", href: a.url }, [
      el("img", { className: "msg__image", src: a.url, alt: a.name, width: "240", height: "180", loading: "lazy" }),
    ]);
  } else if (a.url) {
    file = el("a", { className: "msg__file", href: a.url }, [
      el("i", { className: "bi bi-file-earmark", "aria-hidden": "true" }),
      el("span", { className: "msg__file-name", text: a.name }),
    ]);
  } else {
    file = el("span", { className: "msg__file msg__file--muted" }, [
      el("i", { className: "bi bi-hourglass-split", "aria-hidden": "true" }),
      t("downloading"),
    ]);
  }
  return el("div", { className: "msg__attachment" }, [file]);
}

function messageNode(m) {
  const at = new Date(m.at);
  const bubble = el("div", { className: "msg__bubble" }, [
    m.internal ? el("div", { className: "msg__label", text: t("internal_note") }) : null,
    m.deleted_by_customer ? el("div", { className: "msg__flag msg__flag--danger", text: t("deleted") }) : null,
    m.body ? el("div", { className: "msg__body", text: m.body }) : null,
    ...m.attachments.map(attachmentNode),
  ]);
  const meta = el("div", { className: "msg__meta" }, [
    el("time", { datetime: m.at, title: fullDate(at), text: clock(at) }),
    el("span", { className: "msg__author", text: m.author }),
    m.edited ? el("span", { text: t("edited") }) : null,
    m.direction === "OUTBOUND" && m.status
      ? el("span", { className: `msg__status msg__status--${m.status.toLowerCase()}`, dataset: { status: "" } }, statusNode(m.status))
      : null,
  ]);
  const failed = m.error ? el("div", { className: "msg__failed" }, [el("span", { text: m.error })]) : null;
  const cls = `msg msg--${m.direction.toLowerCase()}${m.internal ? " msg--note" : ""}`;
  return el("li", { className: cls, dataset: { messageId: String(m.id) } }, [bubble, meta, failed]);
}

function dayNode(d) {
  const days = daysAgo(d);
  let label;
  if (days <= 0) label = t("today");
  else if (days === 1) label = t("yesterday");
  else label = d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: TZ });
  return el("li", { className: "msg-day", dataset: { day: dayKey(d) } }, [el("span", { text: label })]);
}

// Same wording as the server's `chat_time` filter: 08:42 today, "Yesterday", then "20 Nov".
function chatTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const days = daysAgo(d);
  if (days <= 0) return clock(d);
  if (days === 1) return t("yesterday");
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: TZ });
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
      el("span", { className: `mf-avatar mf-avatar--${wa ? "success" : "info"}`, "aria-hidden": "true", text: initials(c.contact_name) }),
      el("span", { className: "mf-row__main" }, [
        el("span", { className: "mf-row__top" }, [
          el("span", { className: "mf-row__name", title: c.contact_name, text: c.contact_name }),
          el("time", { className: "mf-row__aside", datetime: c.last_message_at || "", text: chatTime(c.last_message_at) }),
        ]),
        el("span", { className: "mf-row__top" }, [
          el("span", { className: "mf-row__sub", text: c.last_message || t("attachment") }),
          c.unread
            ? el("span", { className: "inbox-row__count", dataset: { unread: "" } }, [
                el("span", { className: "visually-hidden", text: `${t("unread")}: ` }),
                String(c.unread),
              ])
            : null,
        ]),
        el("span", { className: "mf-row__tags" }, [
          el("span", { className: "inbox-row__channel" }, [
            el("i", { className: `bi bi-${wa ? "whatsapp" : "messenger"}`, "aria-hidden": "true" }),
            wa ? "WhatsApp" : "Messenger",
          ]),
          el("span", { text: c.lead_stage ? t("stages")[c.lead_stage] || c.lead_stage : t("no_lead") }),
          c.owner ? null : el("span", { className: "mf-chip mf-chip--warning", text: t("unassigned") }),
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
    try {
      const data = await fetchJSON(`${root.dataset.pollUrl}?${params.toString()}`);
      show(root, ".js-error", false);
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

  // On a phone the chat fills the screen: bring it into view under the scrolled-away top bar.
  if (window.matchMedia("(max-width: 767.98px)").matches && !window.location.hash) {
    root.scrollIntoView({ block: "start" });
  }
  const thread = root.querySelector("[data-thread]");
  if (thread) thread.scrollTop = thread.scrollHeight;
  const attach = root.querySelector("[data-attach]");
  const attachName = root.querySelector("[data-attach-name]");
  if (attach && attachName) {
    attach.addEventListener("change", () => {
      const file = attach.files[0];
      attachName.hidden = !file;
      attachName.textContent = file ? `${t("attached")} ${file.name}` : "";
    });
  }

  function lastDay() {
    const days = list.querySelectorAll(".msg-day[data-day]");
    return days.length ? days[days.length - 1].dataset.day : "";
  }

  function append(messages) {
    messages.forEach((m) => {
      if (list.querySelector(`[data-message-id="${m.id}"]`)) return;
      list.querySelector(".js-empty")?.remove();
      const at = new Date(m.at);
      if (dayKey(at) !== lastDay()) list.append(dayNode(at));
      list.append(messageNode(m));
      lastId = Math.max(lastId, m.id);
    });
    if (messages.length && thread) thread.scrollTop = thread.scrollHeight;
  }

  poller(async () => {
    try {
      const data = await fetchJSON(`${root.dataset.pollUrl}?after=${lastId}&status_since=${encodeURIComponent(statusSince)}`);
      show(root, ".js-error", false);
      statusSince = data.now;
      append(data.messages);
      data.statuses.forEach((s) => {
        const node = list.querySelector(`[data-message-id="${s.id}"] [data-status]`);
        if (node && s.status) setStatus(node, s.status);
      });
      const others = data.presence || [];
      presenceBox.hidden = others.length === 0;
      presenceBox.textContent = others
        .map((p) => t(p.typing ? "typing" : "viewing").replace("%(name)s", p.name))
        .join(", ");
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
    button.setAttribute("aria-busy", "true");
    try {
      const data = await fetchJSON(root.dataset.replyUrl, { method: "POST", body });
      append([data.message]);
      form.reset();
      if (attachName) attachName.hidden = true;
      textarea?.focus();
    } catch (err) {
      errorBox.textContent = err.message || t("send_failed");
      errorBox.hidden = false;
    } finally {
      button.disabled = false;
      button.removeAttribute("aria-busy");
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
