// Role permission matrix: adds a "Tick all" / "Clear" button to each record row. Enhancement only:
// without JavaScript the checkboxes post exactly the same fields.

function boxes(row) {
  return [...row.querySelectorAll('input[type="checkbox"]')];
}

function sync(row, button) {
  const all = boxes(row).every((box) => box.checked);
  const name = row.querySelector(".usr-perm__name")?.textContent.trim() ?? "";
  button.textContent = all ? button.dataset.clear : button.dataset.tick;
  button.setAttribute("aria-label", `${button.textContent}: ${name}`);
}

export function init(form) {
  form.querySelectorAll(".usr-perm").forEach((table) => {
    table.classList.add("usr-perm--js");
    table.querySelectorAll("[data-role-row]").forEach((row) => {
      const cell = row.querySelector(".usr-perm__all");
      if (!cell || boxes(row).length < 2) return;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn btn-link btn-sm usr-perm__tick";
      button.dataset.tick = form.dataset.tickLabel || "Tick all";
      button.dataset.clear = form.dataset.clearLabel || "Clear";
      cell.append(button);
      sync(row, button);
      button.addEventListener("click", () => {
        const check = !boxes(row).every((box) => box.checked);
        boxes(row).forEach((box) => {
          box.checked = check;
        });
        sync(row, button);
      });
      row.addEventListener("change", () => sync(row, button));
    });
  });
}
