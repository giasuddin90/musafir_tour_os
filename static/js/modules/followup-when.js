// Follow-up "When" fields: the quick dates (Today, Tomorrow, …) fill the date field, and on
// today's date the times that have passed are disabled. Without JavaScript the quick dates stay
// hidden and the date and time fields work on their own; the server refuses a past time anyway.

// Today and the time now in the company's time zone, in the fields' own formats
// (en-CA writes a date as YYYY-MM-DD; en-GB with h23 writes a time as HH:MM).
function todayIn(timeZone) {
  return new Intl.DateTimeFormat("en-CA", { timeZone }).format(new Date());
}

function nowIn(timeZone) {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone,
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(new Date());
}

export function init(root) {
  const days = root.querySelector(".followup-when__days");
  const date = root.querySelector('input[type="date"]');
  const time = root.querySelector("select");
  if (!days || !date || !time) return;
  const timeZone = root.dataset.tz || undefined;
  const buttons = [...days.querySelectorAll("[data-date]")];

  const refresh = () => {
    buttons.forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.date === date.value));
    });
    const isToday = date.value === todayIn(timeZone);
    const now = nowIn(timeZone);
    [...time.options].forEach((option) => {
      option.disabled = isToday && option.value <= now;
    });
    if (time.selectedOptions[0]?.disabled) {
      const next = [...time.options].find((option) => !option.disabled);
      if (next) time.value = next.value;
    }
  };

  buttons.forEach((button) => {
    button.addEventListener("click", () => {
      date.value = button.dataset.date;
      refresh();
    });
  });
  date.addEventListener("change", refresh);
  days.hidden = false;
  refresh();
}
