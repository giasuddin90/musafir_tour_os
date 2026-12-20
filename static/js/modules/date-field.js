// Date fields: every <input type="date"> becomes a dd/mm/yyyy text box with a calendar button.
// The browser's own date input is fiddly to type into (one segment at a time, six-digit years,
// no paste, and its order follows the browser's language), so staff type here instead:
//   25122026, 25/12/2026, 25-12-26, 25 Dec 2026, 2026-12-25, today, tomorrow, +7, -1 …
// Slashes are added while typing. The original input stays in the form, hidden, and holds the
// ISO value it submits, so the server, other modules and pages without JavaScript are unchanged.
// Its words and markup come from includes/date_picker.html (translatable).

const pad = (n) => String(n).padStart(2, "0");
const toIso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const toText = (d) => `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}`;
const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const sameDay = (a, b) => Boolean(a && b) && toIso(a) === toIso(b);

// A real calendar day, or null (31/02 is not a date).
function makeDate(year, month, day) {
  if (year < 1000 || year > 9999 || month < 1 || month > 12 || day < 1) return null;
  const date = new Date(year, month - 1, day);
  return date.getMonth() === month - 1 && date.getDate() === day ? date : null;
}

function fromIso(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value || "");
  return match ? makeDate(+match[1], +match[2], +match[3]) : null;
}

function today() {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), now.getDate());
}

// Same month and day, `n` months on; the 31st falls back to the month's last day.
function addMonths(date, n) {
  const first = new Date(date.getFullYear(), date.getMonth() + n, 1);
  const last = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
  return new Date(first.getFullYear(), first.getMonth(), Math.min(date.getDate(), last));
}

// Two-digit years land within 20 years ahead of today, else the century before (90 → 1990).
function fullYear(text) {
  if (text.length === 4) return +text;
  const year = 2000 + +text;
  return year > today().getFullYear() + 20 ? year - 100 : year;
}

const LANG = document.documentElement.lang || "en";
const monthNames = (style, lang) =>
  Array.from({ length: 12 }, (_, m) =>
    new Intl.DateTimeFormat(lang, { month: style }).format(new Date(2026, m, 1)).toLowerCase(),
  );
// "dec", "december" and the page language's names all map to a month number.
const MONTH_WORDS = new Map();
[LANG, "en"].forEach((lang) => {
  ["short", "long"].forEach((style) => {
    monthNames(style, lang).forEach((name, i) => MONTH_WORDS.set(name.replace(".", ""), i + 1));
  });
});

function monthFromWord(word) {
  if (MONTH_WORDS.has(word)) return MONTH_WORDS.get(word);
  if (word.length < 3) return null;
  for (const [name, month] of MONTH_WORDS) if (name.startsWith(word)) return month;
  return null;
}

const WORDS = { today: 0, t: 0, now: 0, tomorrow: 1, tmr: 1, tom: 1, yesterday: -1, yday: -1 };

// What a person typed, as a date; null when it can't be read.
export function parseDate(raw) {
  const text = raw.trim().toLowerCase().replace(/,/g, " ").replace(/\s+/g, " ");
  if (!text) return null;
  const base = today();
  if (text in WORDS) return addDays(base, WORDS[text]);

  let m = /^([+-])\s?(\d{1,4})\s?([dwmy])?$/.exec(text); // +7, -1, +2w, +3m, +1y
  if (m) {
    const n = (m[1] === "-" ? -1 : 1) * +m[2];
    const unit = m[3] || "d";
    if (unit === "d") return addDays(base, n);
    if (unit === "w") return addDays(base, n * 7);
    return addMonths(base, unit === "m" ? n : n * 12);
  }
  m = /^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/.exec(text); // 2026-12-25
  if (m) return makeDate(+m[1], +m[2], +m[3]);
  m = /^(\d{1,2})[-/. ](\d{1,2})(?:[-/. ](\d{2}|\d{4}))?$/.exec(text); // 25/12/2026, 25.12.26, 25/12
  if (m) return makeDate(m[3] ? fullYear(m[3]) : base.getFullYear(), +m[2], +m[1]);
  m = /^(\d{2})(\d{2})(\d{4}|\d{2})?$/.exec(text); // 25122026, 251226, 2512
  if (m) return makeDate(m[3] ? fullYear(m[3]) : base.getFullYear(), +m[2], +m[1]);
  m = /^(\d{1,2})(?:st|nd|rd|th)? ?([a-zঀ-৿.]+) ?(\d{2}|\d{4})?$/.exec(text); // 25 dec 2026
  if (m) {
    const month = monthFromWord(m[2].replace(".", ""));
    return month && makeDate(m[3] ? fullYear(m[3]) : base.getFullYear(), month, +m[1]);
  }
  m = /^([a-zঀ-৿.]+) ?(\d{1,2})(?:st|nd|rd|th)? ?(\d{2}|\d{4})?$/.exec(text); // dec 25 2026
  if (m) {
    const month = monthFromWord(m[1].replace(".", ""));
    return month && makeDate(m[3] ? fullYear(m[3]) : base.getFullYear(), month, +m[2]);
  }
  return null;
}

// One typed character's worth of tidying on a digits-and-slashes value.
function slashStep(value) {
  return value
    .replace(/\/{2,}/g, "/")
    .replace(/^([4-9])$/, "0$1/")
    .replace(/^(\d)\//, "0$1/")
    .replace(/^(\d\d)(\d)/, "$1/$2")
    .replace(/^(\d\d)$/, "$1/")
    .replace(/^(\d\d\/)([2-9])$/, "$10$2/")
    .replace(/^(\d\d\/)(\d)\//, "$10$2/")
    .replace(/^(\d\d\/\d\d)(\d)/, "$1/$2")
    .replace(/^(\d\d\/\d\d)$/, "$1/")
    .replace(/^(\d\d\/\d\d\/\d{4}).+$/, "$1");
}

// Slashes while typing digits: "2" → "2", "25" → "25/", "4" → "04/", "25/1/" → "25/01/".
// Replayed a character at a time, so a burst of digits comes out the same as slow typing.
// Only for plain digits and separators; anything else (words, +7) is left as typed.
export function autoSlash(value) {
  if (!/^\d[\d/.\- ]*$/.test(value)) return value;
  let out = "";
  for (const ch of value) out = slashStep(out + (/\d/.test(ch) ? ch : "/"));
  return out;
}

const longDate = new Intl.DateTimeFormat(LANG, {
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
});
const weekdayInitials = Array.from({ length: 7 }, (_, i) =>
  new Intl.DateTimeFormat(LANG, { weekday: "short" }).format(new Date(2026, 1, 1 + i)).slice(0, 2),
); // 1 Feb 2026 is a Sunday: the calendar's weeks start on Sunday, as in Bangladesh.
const VALUE = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");

export function init(input) {
  const template = document.querySelector("template.mf-date-template");
  if (!template || input.type !== "date" || input.dataset.dateField) return;
  input.dataset.dateField = "on";

  const parts = template.content.cloneNode(true);
  const wrap = parts.querySelector(".mf-date");
  const text = wrap.querySelector(".mf-date__text");
  const toggle = wrap.querySelector(".mf-date__toggle");
  const pop = wrap.querySelector(".mf-date__pop");
  const grid = wrap.querySelector(".mf-date__grid");
  const monthSelect = wrap.querySelector(".mf-date__month");
  const yearSelect = wrap.querySelector(".mf-date__year");
  const navs = wrap.querySelectorAll("[data-step]");
  const todayButton = wrap.querySelector('[data-pick="today"]');
  const clearButton = wrap.querySelector('[data-pick="clear"]');
  const error = parts.querySelector(".mf-date__error");
  const messages = {};
  parts.querySelectorAll("[data-msg]").forEach((node) => {
    messages[node.dataset.msg] = node.textContent;
  });

  // The visible box takes the field's label, help text, size and state; the original input
  // keeps its id and name so the form, the server and other modules still find it.
  const id = input.id ? `${input.id}-text` : "";
  if (id) {
    text.id = id;
    Array.from(input.labels || []).forEach((label) => {
      label.htmlFor = id;
    });
    error.id = `${id}-error`;
  }
  const describedBy = input.getAttribute("aria-describedby") || "";
  if (describedBy) text.setAttribute("aria-describedby", describedBy);
  input.classList.forEach((name) => name !== "form-control" && text.classList.add(name));
  // A placeholder on the original input (a date filter: "Issued from") replaces dd/mm/yyyy.
  ["aria-invalid", "title", "placeholder"].forEach((attr) => {
    if (input.hasAttribute(attr)) text.setAttribute(attr, input.getAttribute(attr));
  });
  text.required = input.required;
  text.disabled = input.disabled;
  text.readOnly = input.readOnly;
  toggle.disabled = input.disabled || input.readOnly;
  // Tab goes field to field; the calendar opens with a click, a tap or Alt+Down from the box.
  toggle.tabIndex = -1;
  text.setAttribute("aria-keyshortcuts", "Alt+ArrowDown");
  input.required = false; // a hidden required input would block the form with no message
  clearButton.hidden = text.required;

  input.before(wrap);
  wrap.after(error);
  wrap.append(input);
  input.hidden = true;
  input.tabIndex = -1;

  const min = fromIso(input.min);
  const max = fromIso(input.max);
  const inRange = (d) => (!min || d >= min) && (!max || d <= max);
  const clamp = (d) => (min && d < min ? min : max && d > max ? max : d);

  let view = null; // first of the month the calendar shows
  let focusDay = null; // the day the arrow keys move from

  const showError = (message) => {
    error.textContent = message;
    error.hidden = !message;
    wrap.classList.toggle("mf-date--invalid", Boolean(message));
    text.setCustomValidity(message);
    const ids = describedBy.split(" ").filter(Boolean);
    if (message && error.id) ids.push(error.id);
    if (ids.length) text.setAttribute("aria-describedby", ids.join(" "));
    if (message) text.setAttribute("aria-invalid", "true");
    else if (!input.hasAttribute("aria-invalid")) text.removeAttribute("aria-invalid");
  };

  // Why a date can't be used ("" when it can).
  const problem = (date) => {
    if (min && date < min) return messages.min.replace("%(date)s", toText(min));
    if (max && date > max) return messages.max.replace("%(date)s", toText(max));
    return "";
  };

  // Store a date (or null) in the real input and tell listeners, as a native picker would.
  const commit = (date) => {
    const iso = date ? toIso(date) : "";
    text.value = date ? toText(date) : "";
    showError(date ? problem(date) : "");
    if (iso === VALUE.get.call(input)) return;
    VALUE.set.call(input, iso);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
  };

  // Read what was typed: tidy it into dd/mm/yyyy, or say what's wrong. True when it's usable.
  const settle = () => {
    if (!text.value.trim()) {
      commit(null);
      return true;
    }
    const date = parseDate(text.value);
    if (!date) {
      showError(messages.format);
      VALUE.set.call(input, "");
      return false;
    }
    commit(date);
    return !problem(date);
  };

  // Code that sets input.value (the follow-up quick dates, form reset) updates the box too.
  const showStored = () => {
    const date = fromIso(VALUE.get.call(input));
    text.value = date ? toText(date) : "";
    showError(date ? problem(date) : "");
    if (!pop.hidden) render(date || today());
  };
  Object.defineProperty(input, "value", {
    configurable: true,
    get() {
      return VALUE.get.call(this);
    },
    set(value) {
      VALUE.set.call(this, value);
      showStored();
    },
  });
  input.form?.addEventListener("reset", () => setTimeout(showStored));

  // ---- Calendar ----

  // Years to pick from: the field's min/max, else a century back and 30 years ahead.
  const yearRange = (shown) => {
    const now = today().getFullYear();
    const from = min ? min.getFullYear() : Math.min(now - 100, shown);
    const to = max ? max.getFullYear() : Math.max(now + 30, shown);
    return [from, to];
  };

  const fillSelects = (shown) => {
    monthSelect.replaceChildren(
      ...monthNames("long", LANG).map(
        (name, i) => new Option(name.charAt(0).toUpperCase() + name.slice(1), String(i)),
      ),
    );
    const [from, to] = yearRange(shown);
    const years = [];
    for (let y = to; y >= from; y -= 1) years.push(new Option(String(y), String(y)));
    yearSelect.replaceChildren(...years);
  };

  const render = (target) => {
    const picked = fromIso(VALUE.get.call(input));
    focusDay = target;
    view = new Date(target.getFullYear(), target.getMonth(), 1);
    if (!yearSelect.querySelector(`option[value="${view.getFullYear()}"]`)) {
      fillSelects(view.getFullYear());
    }
    monthSelect.value = String(view.getMonth());
    yearSelect.value = String(view.getFullYear());
    navs[0].disabled = Boolean(min) && view <= new Date(min.getFullYear(), min.getMonth(), 1);
    navs[1].disabled = Boolean(max) && view >= new Date(max.getFullYear(), max.getMonth(), 1);
    todayButton.disabled = !inRange(today());

    const cells = weekdayInitials.map((name) => {
      const head = document.createElement("span");
      head.className = "mf-date__weekday";
      head.setAttribute("aria-hidden", "true");
      head.textContent = name;
      return head;
    });
    const start = addDays(view, -view.getDay());
    const now = today();
    for (let i = 0; i < 42; i += 1) {
      const day = addDays(start, i);
      const button = document.createElement("button");
      button.type = "button";
      button.className = "mf-date__day";
      button.textContent = String(day.getDate());
      button.dataset.iso = toIso(day);
      button.setAttribute("aria-label", longDate.format(day));
      button.tabIndex = sameDay(day, target) ? 0 : -1;
      if (day.getMonth() !== view.getMonth()) button.classList.add("mf-date__day--out");
      if (sameDay(day, now)) {
        button.classList.add("mf-date__day--today");
        button.setAttribute("aria-current", "date");
      }
      if (sameDay(day, picked)) {
        button.classList.add("mf-date__day--picked");
        button.setAttribute("aria-pressed", "true");
      }
      button.disabled = !inRange(day);
      cells.push(button);
    }
    grid.replaceChildren(...cells);
  };

  const focusOn = (date) => {
    if (date.getMonth() !== view.getMonth() || date.getFullYear() !== view.getFullYear()) {
      render(date);
    }
    focusDay = date;
    grid.querySelectorAll(".mf-date__day").forEach((b) => {
      b.tabIndex = b.dataset.iso === toIso(date) ? 0 : -1;
    });
    grid.querySelector(`[data-iso="${toIso(date)}"]`)?.focus();
  };

  // Below the box, or above it when the page has no room; right-aligned near the right edge.
  const place = () => {
    pop.classList.remove("mf-date__pop--up", "mf-date__pop--end");
    const box = wrap.getBoundingClientRect();
    const size = pop.getBoundingClientRect();
    const roomBelow = window.innerHeight - box.bottom;
    if (size.height > roomBelow && box.top > roomBelow) pop.classList.add("mf-date__pop--up");
    if (size.right > document.documentElement.clientWidth) pop.classList.add("mf-date__pop--end");
  };

  const onOutside = (event) => {
    if (!wrap.contains(event.target)) close(false);
  };

  const open = (moveFocus) => {
    if (!pop.hidden || toggle.disabled) return;
    settle();
    const start = clamp(fromIso(VALUE.get.call(input)) || today());
    fillSelects(start.getFullYear());
    render(start);
    pop.hidden = false;
    toggle.setAttribute("aria-expanded", "true");
    wrap.classList.add("mf-date--open");
    place();
    document.addEventListener("pointerdown", onOutside);
    if (moveFocus) focusOn(focusDay);
  };

  function close(returnFocus) {
    if (pop.hidden) return;
    pop.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
    wrap.classList.remove("mf-date--open");
    document.removeEventListener("pointerdown", onOutside);
    if (returnFocus) text.focus();
  }

  const pick = (date) => {
    commit(date);
    close(true);
  };

  // ---- Typing ----

  text.value = fromIso(VALUE.get.call(input)) ? toText(fromIso(VALUE.get.call(input))) : "";
  text.addEventListener("input", (event) => {
    const atEnd = text.selectionStart === text.value.length;
    if (event.inputType === "insertText" && atEnd) text.value = autoSlash(text.value);
    if (event.inputType === "insertFromPaste") {
      const date = parseDate(text.value);
      if (date) text.value = toText(date);
    }
    if (!error.hidden) {
      const date = parseDate(text.value);
      if (!text.value.trim() || (date && !problem(date))) showError("");
    }
    if (!pop.hidden) {
      const date = parseDate(text.value);
      if (date) render(date);
    }
  });
  text.addEventListener("blur", (event) => {
    if (!wrap.contains(event.relatedTarget)) settle();
  });
  text.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      if (!settle()) event.preventDefault();
      close(false);
    } else if (event.key === "Escape" && !pop.hidden) {
      event.preventDefault();
      close(true);
    } else if (event.key === "ArrowDown" && event.altKey) {
      event.preventDefault();
      open(true);
    } else if ((event.key === "ArrowUp" || event.key === "ArrowDown") && !text.readOnly) {
      // Up and down move a day, like a number field; empty starts from today.
      event.preventDefault();
      const date = parseDate(text.value) || today();
      const next = text.value.trim() ? addDays(date, event.key === "ArrowUp" ? 1 : -1) : date;
      if (inRange(next)) commit(next);
      if (!pop.hidden) render(next);
    }
  });

  // ---- Calendar events ----

  toggle.addEventListener("click", () => (pop.hidden ? open(true) : close(true)));
  navs.forEach((nav) => {
    nav.addEventListener("click", () => render(addMonths(view, +nav.dataset.step)));
  });
  const jump = () => render(clamp(new Date(+yearSelect.value, +monthSelect.value, 1)));
  monthSelect.addEventListener("change", jump);
  yearSelect.addEventListener("change", jump);
  todayButton.addEventListener("click", () => pick(today()));
  clearButton.addEventListener("click", () => pick(null));
  grid.addEventListener("click", (event) => {
    const day = event.target.closest(".mf-date__day");
    if (day && !day.disabled) pick(fromIso(day.dataset.iso));
  });
  grid.addEventListener("keydown", (event) => {
    const moves = {
      ArrowLeft: (d) => addDays(d, -1),
      ArrowRight: (d) => addDays(d, 1),
      ArrowUp: (d) => addDays(d, -7),
      ArrowDown: (d) => addDays(d, 7),
      Home: (d) => addDays(d, -d.getDay()),
      End: (d) => addDays(d, 6 - d.getDay()),
      PageUp: (d) => addMonths(d, event.shiftKey ? -12 : -1),
      PageDown: (d) => addMonths(d, event.shiftKey ? 12 : 1),
    };
    if (!moves[event.key] || !focusDay) return;
    event.preventDefault();
    focusOn(clamp(moves[event.key](focusDay)));
  });
  pop.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation(); // don't also close a modal the field sits in
      close(true);
    }
  });
  wrap.addEventListener("focusout", (event) => {
    if (!pop.hidden && event.relatedTarget && !wrap.contains(event.relatedTarget)) close(false);
  });
}
