// Print button on documents: hidden until JavaScript runs, then opens the browser's print dialog.
export function init(button) {
  button.hidden = false;
  button.addEventListener("click", () => window.print());
}
