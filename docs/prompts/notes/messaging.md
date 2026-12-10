# Messaging (inbox): UI polish notes

From the `ui-polish.md` run on the inbox. Read before another chat-style or two-pane console.

## Pages done

`messaging/inbox.html`, `conversation.html`, `includes/conversation_list.html`,
`includes/message.html` (also used by `crm/lead_detail.html` and `customers/profile.html`).
Styles in `pages/inbox.css`, behaviour in `js/modules/inbox.js`.

## Layout

- Phone (<768px): one pane at a time. `/inbox/` shows the list; an open chat hides the list and
  fills the screen (`100dvh`), thread scrolls inside, composer pinned at the pane foot. The page
  sets `body_class` `app-body--chat`, which hides the top-bar meta and actions on a phone. The back
  arrow keeps the list filters (`filter_qs`).
- 768–1399px: list + chat side by side at a fixed height; the lead panel spans the row below them
  (its sections in an auto-fit grid). A person-card icon (`.inbox__info`, `href="#inbox-side"`)
  jumps to it. 1400px+: three panes (at 1280px the chat would be only ~370px wide).

## Rules the rest must follow

- One orange button: Send. "Take this chat", "Create invoice", "Assign" are outline.
- Ownership lives in the side panel; the chat header only shows "Assigned to X" or an
  "Unassigned" warning chip.
- Message details (time, author, status) use gaps, never "·". In the chat the time is `H:i` (same as
  `chat_time` in the list) with the full date in `title`; timelines show `j M Y, H:i` plus channel.
- Delivery status = icon + word (`.msg__status--<status>`): clock queued, check2 sent,
  check2-all delivered/read (read in info colour), x-circle failed (danger) + Retry under the bubble.
- Images preview only in the chat (`in_chat`), always through `messaging:attachment`.
- JS labels come from `inbox_js_strings()` (`json_script` id `inbox-strings`, rendered by the list
  partial). Add a key there instead of typing English in `inbox.js`. JS formats dates in Asia/Dhaka.
- The JSON API shapes are unchanged; URLs in `views_api` come from `reverse()`.

## Decisions

- The Unread tab count is unread *messages* (`services.unread_total`), matching the sidebar badge.
- Phone stays in the chat header (user decision). "How sync works" help block removed.
- Enter does not send (a phone keyboard's Enter must add a line).
