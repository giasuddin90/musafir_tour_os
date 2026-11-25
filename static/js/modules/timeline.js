// Customer timeline: show the channel picker only for replies.
export function init(root) {
  const form = root.querySelector("[data-timeline-form]");
  if (!form) return;
  const kind = form.querySelector("select[name=kind]");
  const channel = form.querySelector("[data-channel-field]");
  const sync = () => {
    channel.hidden = kind.value !== "REPLY";
  };
  kind.addEventListener("change", sync);
  sync();
}
