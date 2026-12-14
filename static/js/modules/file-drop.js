// File drop zone: the native file input is stretched invisibly over a dashed box, so clicking,
// keyboard and dropping a file all use the browser's own input. This module only draws the box
// and shows the chosen file (name, size, a thumbnail for images). Without JavaScript the plain
// file input shows instead.

const KB = 1024;

function formatSize(bytes) {
  if (bytes < KB) return `${bytes} B`;
  if (bytes < KB * KB) return `${Math.round(bytes / KB)} KB`;
  return `${(bytes / (KB * KB)).toFixed(1)} MB`;
}

function initZone(zone) {
  const input = zone.querySelector('input[type="file"]');
  const prompt = zone.querySelector("[data-drop-prompt]");
  const file = zone.querySelector("[data-drop-file]");
  const thumb = zone.querySelector("[data-drop-thumb]");
  const pdf = zone.querySelector("[data-drop-pdf]");
  const name = zone.querySelector("[data-drop-name]");
  const size = zone.querySelector("[data-drop-size]");
  if (!input || !prompt || !file) return;
  let objectUrl = null;

  const show = () => {
    const chosen = input.files && input.files[0];
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = null;
    prompt.hidden = Boolean(chosen);
    file.hidden = !chosen;
    zone.classList.toggle("is-filled", Boolean(chosen));
    if (!chosen) return;
    name.textContent = chosen.name;
    size.textContent = formatSize(chosen.size);
    const isImage = chosen.type.startsWith("image/");
    if (isImage) {
      objectUrl = URL.createObjectURL(chosen);
      thumb.src = objectUrl;
    }
    thumb.hidden = !isImage;
    pdf.hidden = isImage;
  };

  ["dragenter", "dragover"].forEach((type) => {
    input.addEventListener(type, () => zone.classList.add("is-over"));
  });
  ["dragleave", "drop"].forEach((type) => {
    input.addEventListener(type, () => zone.classList.remove("is-over"));
  });
  input.addEventListener("change", show);
  zone.classList.add("is-enhanced");
  show();
}

export function init(root) {
  root.querySelectorAll("[data-drop]").forEach(initZone);
}
