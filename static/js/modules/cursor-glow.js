// Cursor spotlight: an orange glow that follows the pointer across the page and lights up
// the element it is attached to (sign-in hero). Decoration only: skipped on touch screens
// and when the user asks for reduced motion.
const ACTIVE = "auth-hero--cursor";

export function init(root) {
  const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  if (!finePointer.matches || reducedMotion.matches) return;

  let frame = 0;
  let x = 0;
  let y = 0;

  const paint = () => {
    frame = 0;
    const box = root.getBoundingClientRect();
    root.style.setProperty("--auth-cursor-x", `${x - box.left}px`);
    root.style.setProperty("--auth-cursor-y", `${y - box.top}px`);
    root.classList.add(ACTIVE);
  };

  // Listen on the whole page, so the glow keeps following while the pointer is over the form.
  document.addEventListener("pointermove", (event) => {
    if (event.pointerType !== "mouse" && event.pointerType !== "pen") return;
    x = event.clientX;
    y = event.clientY;
    if (!frame) frame = window.requestAnimationFrame(paint);
  });
  document.documentElement.addEventListener("pointerleave", () => root.classList.remove(ACTIVE));
  window.addEventListener("blur", () => root.classList.remove(ACTIVE));
}
