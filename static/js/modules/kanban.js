// Lead board: native drag-and-drop; the per-card "Move to stage" form stays as the keyboard path.
import { fetchJSON } from "../utils/api.js";
import { qsa } from "../utils/dom.js";

export function init(root) {
  root.classList.add("kanban--enhanced");
  const errorBox = root.querySelector(".js-error");
  let dragged = null;

  function showError(message) {
    errorBox.textContent = message;
    errorBox.hidden = false;
  }

  function updateCounts() {
    qsa(".kanban__col", root).forEach((col) => {
      const count = col.querySelectorAll(".kanban__card").length;
      col.querySelector("[data-count]").textContent = count;
      const barCount = document.querySelector(`[data-count-for="${col.dataset.stage}"]`);
      if (barCount) barCount.textContent = count;
    });
  }

  async function move(card, toStage, fromList) {
    const body = { to_stage: toStage };
    if (toStage === "LOST") {
      const select = card.querySelector("select[name=loss_reason]");
      if (!select.value) {
        fromList.append(card);
        showError("Choose a loss reason in the card's move menu, then press Move.");
        const menu = card.querySelector("details");
        if (menu) menu.open = true;
        card.querySelector("select[name=to_stage]").value = "LOST";
        select.focus();
        return;
      }
      body.loss_reason_id = select.value;
    }
    try {
      await fetchJSON(card.dataset.moveUrl, { method: "POST", body });
      errorBox.hidden = true;
      card.querySelector("select[name=to_stage]").value = toStage;
    } catch (err) {
      fromList.append(card);
      showError(err.message || "The lead could not be moved.");
    }
    updateCounts();
  }

  qsa(".kanban__card", root).forEach((card) => {
    card.addEventListener("dragstart", (e) => {
      dragged = card;
      card.classList.add("kanban__card--dragging");
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", card.dataset.lead);
    });
    card.addEventListener("dragend", () => card.classList.remove("kanban__card--dragging"));
  });

  qsa("[data-dropzone]", root).forEach((list) => {
    list.addEventListener("dragover", (e) => {
      e.preventDefault();
      list.classList.add("kanban__list--over");
    });
    list.addEventListener("dragleave", () => list.classList.remove("kanban__list--over"));
    list.addEventListener("drop", (e) => {
      e.preventDefault();
      list.classList.remove("kanban__list--over");
      if (!dragged || dragged.parentElement === list) return;
      const from = dragged.parentElement;
      list.prepend(dragged);
      move(dragged, list.dataset.dropzone, from);
    });
  });
}
