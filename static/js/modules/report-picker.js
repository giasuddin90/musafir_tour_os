// Report picker (<details class="rp-picker">): the server renders it open, so without JavaScript every
// report is listed. On a phone this closes it, so the report itself is near the top; from 768px it
// stays open (CSS hides the summary there).

const DESKTOP = window.matchMedia("(min-width: 768px)");

export function init(picker) {
  const sync = () => {
    picker.open = DESKTOP.matches;
  };
  sync();
  DESKTOP.addEventListener("change", sync);
}
