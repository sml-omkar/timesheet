document.addEventListener("DOMContentLoaded", () => {
  const menu = document.querySelector(".menu-toggle");
  const sidebar = document.querySelector(".sidebar");
  const closeMenu = () => {
    const wasOpen = sidebar?.classList.contains("open");
    if (sidebar) sidebar.classList.remove("open");
    document.body.classList.remove("nav-open");
    if (menu) menu.setAttribute("aria-expanded", "false");
    if (wasOpen) menu?.focus();
  };
  if (menu) {
    menu.addEventListener("click", () => {
      const open = sidebar.classList.toggle("open");
      document.body.classList.toggle("nav-open", open);
      menu.setAttribute("aria-expanded", String(open));
      if (open) sidebar.querySelector(".sidebar-close")?.focus();
    });
    document.querySelector(".sidebar-close")?.addEventListener("click", closeMenu);
    document.querySelector(".nav-scrim")?.addEventListener("click", closeMenu);
    document.addEventListener("click", event => {
      if (!sidebar.contains(event.target) && !menu.contains(event.target)) closeMenu();
    });
    document.addEventListener("keydown", event => {
      if (event.key === "Escape") closeMenu();
      if (event.key !== "Tab" || !sidebar.classList.contains("open")) return;
      const items = Array.from(sidebar.querySelectorAll("a, button")).filter(item => item.offsetParent !== null);
      if (event.shiftKey && document.activeElement === items[0]) {
        event.preventDefault();
        items[items.length - 1].focus();
      } else if (!event.shiftKey && document.activeElement === items[items.length - 1]) {
        event.preventDefault();
        items[0].focus();
      }
    });
    window.matchMedia("(min-width: 961px)").addEventListener("change", event => {
      if (event.matches) closeMenu();
    });
  }
  const form = document.querySelector("#sheet-form");
  if (!form) return;
  const list = form.querySelector("#entry-list");
  const total = form.querySelector("#id_form-TOTAL_FORMS");
  const template = form.querySelector("#entry-template");
  const update = () => {
    let minutes = 0;
    for (const row of list.querySelectorAll("[data-entry-row]")) {
      if (row.querySelector('input[name$="-DELETE"]').checked) { row.hidden = true; continue; }
      const start = row.querySelector('input[name$="-start"]').value;
      const end = row.querySelector('input[name$="-end"]').value;
      const isBreak = row.querySelector('input[name$="-is_break"]').checked;
      const toMinutes = value => { const [h, m] = value.split(":").map(Number); return h * 60 + m; };
      if (start && end && !isBreak) minutes += Math.max(0, toMinutes(end) - toMinutes(start));
    }
    const hours = Math.floor(minutes / 60), mins = minutes % 60;
    form.querySelector("#total-time").textContent = hours + "h" + (mins ? " " + String(mins).padStart(2, "0") + "m" : "");
  };
  form.querySelector("#add-entry").addEventListener("click", () => {
    const i = Number(total.value);
    if (i >= 50) return;
    const body = document.createElement("tbody");
    body.innerHTML = template.innerHTML.replaceAll("__prefix__", String(i));
    list.appendChild(body.firstElementChild);
    total.value = i + 1;
    update();
  });
  list.addEventListener("click", event => {
    const button = event.target.closest(".remove-entry");
    if (!button) return;
    const row = button.closest("[data-entry-row]");
    row.querySelector('input[name$="-DELETE"]').checked = true;
    row.querySelectorAll("input, textarea, select").forEach(input => input.removeAttribute("required"));
    update();
  });
  form.addEventListener("input", update);
  form.addEventListener("change", update);
  update();
});

document.addEventListener("DOMContentLoaded", () => {
  const form = document.querySelector("#export-days");
  if (!form) return;
  const all = document.querySelector("#select-all-days");
  const mobileAll = document.querySelector("#select-all-mobile");
  const days = Array.from(document.querySelectorAll('input[name="dates"][form="export-days"]'));
  const button = document.querySelector("#download-days");
  const count = document.querySelector("#selection-count");
  const update = () => {
    const selected = days.filter(day => day.checked).length;
    all.checked = days.length > 0 && selected === days.length;
    all.indeterminate = selected > 0 && selected < days.length;
    all.disabled = days.length === 0;
    if (mobileAll) {
      mobileAll.checked = all.checked;
      mobileAll.indeterminate = all.indeterminate;
      mobileAll.disabled = all.disabled;
    }
    button.disabled = selected === 0;
    count.textContent = selected ? selected + (selected === 1 ? " day selected" : " days selected") : "Select days to download";
  };
  all.addEventListener("change", () => {
    days.forEach(day => { day.checked = all.checked; });
    update();
  });
  mobileAll?.addEventListener("change", () => {
    days.forEach(day => { day.checked = mobileAll.checked; });
    update();
  });
  days.forEach(day => day.addEventListener("change", update));
  update();
});

document.addEventListener("DOMContentLoaded", () => {
  const groups = Array.from(document.querySelectorAll("[data-inline-sheet]"));
  if (!groups.length) return;
  document.documentElement.classList.add("js-inline");
  const controls = group => group.querySelectorAll(".cell-editor input, .cell-editor textarea, .cell-editor select");
  const setEditing = (group, editing) => {
    group.classList.toggle("editing", editing);
    controls(group).forEach(input => { input.disabled = !editing; });
    const busy = groups.some(item => item.classList.contains("editing"));
    groups.forEach(item => {
      const button = item.querySelector(".start-inline");
      if (button) button.disabled = busy;
    });
  };
  const updateSpan = group => {
    const count = group.querySelectorAll("[data-entry-row]").length;
    group.querySelectorAll(".day-cell").forEach(cell => { cell.rowSpan = count; });
  };
  groups.forEach(group => {
    const form = document.getElementById(group.dataset.form);
    const total = form.elements.namedItem("form-TOTAL_FORMS");
    group.querySelector(".start-inline").addEventListener("click", () => {
      setEditing(group, true);
      group.querySelector(".time-editor input")?.focus();
    });
    group.querySelector(".cancel-inline").addEventListener("click", () => {
      form.reset();
      group.querySelectorAll("[data-added-row]").forEach(row => row.remove());
      group.querySelectorAll(".deleted-row").forEach(row => {
        row.classList.remove("deleted-row");
        row.querySelector(".remove-inline").textContent = "Remove row";
      });
      updateSpan(group);
      setEditing(group, false);
    });
    group.querySelector(".add-inline").addEventListener("click", () => {
      const index = Number(total.value);
      if (index >= 50) return;
      const body = document.createElement("tbody");
      body.innerHTML = group.querySelector(".inline-template").innerHTML.replaceAll("__prefix__", String(index));
      const row = body.firstElementChild;
      row.dataset.addedRow = "1";
      group.appendChild(row);
      total.value = index + 1;
      row.querySelectorAll(".cell-editor input, .cell-editor textarea, .cell-editor select").forEach(input => { input.disabled = false; });
      updateSpan(group);
      row.querySelector("textarea")?.focus();
    });
    group.addEventListener("click", event => {
      const button = event.target.closest(".remove-inline");
      if (!button) return;
      const row = button.closest("[data-entry-row]");
      const deleted = row.querySelector('input[name$="-DELETE"]');
      deleted.checked = !deleted.checked;
      row.classList.toggle("deleted-row", deleted.checked);
      button.textContent = deleted.checked ? "Undo removal" : "Remove row";
    });
    if (group.classList.contains("editing")) {
      group.querySelectorAll("[data-entry-row]").forEach(row => {
        if (row.querySelector('input[name$="-DELETE"]')?.checked) {
          row.classList.add("deleted-row");
          row.querySelector(".remove-inline").textContent = "Undo removal";
        }
      });
      setEditing(group, true);
    }
  });
});

document.addEventListener("DOMContentLoaded", () => {
  const banner = document.querySelector("[data-next-midnight]");
  if (!banner) return;
  let dirty = false;
  const markDirty = event => {
    if (event.target.closest("#sheet-form, .cell-editor")) dirty = true;
  };
  document.addEventListener("input", markDirty);
  document.addEventListener("change", markDirty);
  document.addEventListener("click", event => {
    if (event.target.closest("#add-entry, .remove-entry, .add-inline, .remove-inline")) dirty = true;
  });
  const remaining = new Date(banner.dataset.nextMidnight).getTime() - Date.now();
  if (!Number.isFinite(remaining)) return;
  window.setTimeout(() => {
    if (dirty || document.querySelector("[data-inline-sheet].editing")) {
      banner.hidden = false;
    } else {
      window.location.reload();
    }
  }, Math.max(0, remaining) + 1200);
  banner.querySelector(".refresh-day").addEventListener("click", () => {
    if (!dirty || window.confirm("Refresh the page and discard unsaved changes?")) window.location.reload();
  });
});
