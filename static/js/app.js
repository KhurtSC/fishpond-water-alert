/* Small improvements for the pages. Every page also works without this file:
   the filters then have a button and Delete opens its own confirm page. */
"use strict";

const ROWS_PER_PAGE = 20;

/* ---------- Phone menu ---------- */

const menuButton = document.querySelector(".menu-button");
if (menuButton) {
  const menu = document.getElementById("site-menu");
  const setOpen = (open) => {
    menu.classList.toggle("open", open);
    menuButton.setAttribute("aria-expanded", open);
  };
  menuButton.addEventListener("click", () => setOpen(!menu.classList.contains("open")));
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && menu.classList.contains("open")) {
      setOpen(false);
      menuButton.focus();
    }
  });
}

/* ---------- Pond search ---------- */

// Type part of a name instead of scrolling a long list. The real <select>
// stays in the form, hidden, so the form sends the same value as before and
// the page without JavaScript still has the plain list.
for (const select of document.querySelectorAll("select[data-search]")) {
  const id = select.id;
  const box = document.createElement("div");
  box.className = "combo";
  box.innerHTML =
    `<input id="${id}" type="text" role="combobox" autocomplete="off" spellcheck="false"` +
    ` placeholder="Type a pond name" aria-autocomplete="list" aria-expanded="false"` +
    ` aria-controls="${id}-options"><ul id="${id}-options" role="listbox" hidden></ul>`;
  select.id = `${id}-list`;
  select.dataset.focus = id; // the label and a restored focus go to the search box
  select.hidden = true;
  select.after(box);
  const input = box.querySelector("input");
  const list = box.querySelector("ul");
  const options = [...select.options];
  let shown = [];
  let active = -1;

  const showChosen = () => { input.value = select.selectedOptions[0]?.text ?? ""; };
  const mark = (index) => {
    active = index;
    shown.forEach((item, i) => item.setAttribute("aria-selected", i === index));
    if (index < 0) return input.removeAttribute("aria-activedescendant");
    input.setAttribute("aria-activedescendant", shown[index].id);
    shown[index].scrollIntoView({ block: "nearest" });
  };
  const close = () => {
    list.hidden = true;
    input.setAttribute("aria-expanded", "false");
    mark(-1);
  };
  const open = (words) => {
    const query = words.trim().toLowerCase();
    shown = options
      .filter((option) => option.text.toLowerCase().includes(query))
      .map((option, i) => {
        const item = document.createElement("li");
        item.id = `${id}-option-${i}`;
        item.setAttribute("role", "option");
        item.dataset.value = option.value;
        item.textContent = option.text;
        return item;
      });
    if (shown.length) list.replaceChildren(...shown);
    else list.innerHTML = `<li class="combo-empty">No pond matches “${words.trim().replace(/[<&]/g, "")}”</li>`;
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    mark(query && shown.length ? 0 : -1);
  };
  const choose = (item) => {
    const changed = select.value !== item.dataset.value;
    select.value = item.dataset.value;
    showChosen();
    close();
    if (changed) select.dispatchEvent(new Event("change", { bubbles: true }));
  };

  showChosen();
  input.addEventListener("focus", () => input.select()); // typing replaces the name
  input.addEventListener("click", () => { if (list.hidden) open(""); });
  input.addEventListener("input", () => open(input.value));
  // Typing is not a choice yet: only a picked pond changes the form.
  input.addEventListener("change", (event) => event.stopPropagation());
  input.addEventListener("blur", () => { close(); showChosen(); });
  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (list.hidden) return open("");
      const step = event.key === "ArrowDown" ? 1 : -1;
      if (shown.length) mark(Math.min(Math.max(active + step, 0), shown.length - 1));
    } else if (event.key === "Enter" && !list.hidden) {
      event.preventDefault(); // never send the form with half a name
      if (active >= 0) choose(shown[active]);
    } else if (event.key === "Escape" && !list.hidden) {
      event.stopPropagation();
      close();
      showChosen();
    }
  });
  list.addEventListener("mousedown", (event) => event.preventDefault()); // keep the focus
  list.addEventListener("click", (event) => {
    const item = event.target.closest("[role=option]");
    if (item) choose(item);
  });
  // A pond chosen elsewhere, like a tile on the dashboard, shows here too.
  select.addEventListener("change", showChosen);
}

/* ---------- Filters that apply when they change ---------- */

for (const form of document.querySelectorAll("form[data-autosubmit]")) {
  form.addEventListener("change", (event) => {
    if (event.target.classList.contains("date-native")) return;
    if (!form.reportValidity()) return;
    // The page reloads, so remember where the keyboard focus was.
    sessionStorage.setItem("focus", event.target.dataset.focus ?? event.target.id);
    form.requestSubmit();
  });
  // Leave empty filters out of the address.
  form.addEventListener("formdata", (event) => {
    for (const [name, value] of [...event.formData]) {
      if (value === "") event.formData.delete(name);
    }
  });
}
const focusId = sessionStorage.getItem("focus");
if (focusId) {
  sessionStorage.removeItem("focus");
  document.getElementById(focusId)?.focus({ preventScroll: true });
}

/* ---------- Date fields ---------- */

for (const button of document.querySelectorAll("[data-calendar]")) {
  const [text, native] = button.parentElement.querySelectorAll("input");
  button.addEventListener("click", () => {
    native.value = text.value; // ignored by the browser when it is not a date
    native.showPicker();
  });
  native.addEventListener("change", () => {
    text.value = native.value; // always YYYY-MM-DD
    text.dispatchEvent(new Event("change", { bubbles: true }));
  });
}

/* ---------- Are you sure? ---------- */

const dialog = document.getElementById("confirm-dialog");
if (dialog) {
  const dialogForm = dialog.querySelector("form");
  const accept = dialog.querySelector("[data-accept]");
  let waitingForm = null; // the form to send after "yes"; empty for a delete link

  const ask = (source) => {
    document.getElementById("confirm-message").textContent = source.dataset.confirm;
    accept.textContent = source.dataset.acceptLabel || "Yes, delete";
    accept.classList.toggle("danger", !waitingForm);
    dialog.showModal(); // focus goes to Cancel, the first button
  };

  for (const link of document.querySelectorAll("a[data-confirm]")) {
    link.addEventListener("click", (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey) return; // a new tab
      event.preventDefault();
      waitingForm = null;
      dialogForm.action = link.href;
      ask(link);
    });
  }
  for (const form of document.querySelectorAll("form[data-confirm]")) {
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      waitingForm = form;
      ask(form);
    });
  }
  dialogForm.addEventListener("submit", (event) => {
    if (!waitingForm) return; // a delete: send this form to the link's address
    event.preventDefault();
    waitingForm.submit(); // submit() does not ask a second time
  });
  dialog.querySelector("[data-cancel]").addEventListener("click", () => dialog.close());
}

/* ---------- Trend charts ---------- */

const svgElement = (name, attributes = {}, text) => {
  const element = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
  if (text !== undefined) element.textContent = text;
  return element;
};

/* Round numbers for the axis, for example 4, 5, 6 and never 4.3, 5.1, 5.9. */
function niceTicks(low, high) {
  const rough = (high - low) / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((n) => n * power).find((n) => n >= rough);
  const ticks = [];
  for (let n = Math.ceil(low / step); n * step <= high; n += 1) ticks.push(n * step);
  return { ticks, decimals: step < 1 ? 1 : 0 };
}

const shortDate = (time) =>
  new Date(time).toLocaleDateString("en", { month: "short", day: "numeric" });

function drawChart(figure, data) {
  const plot = figure.querySelector("[data-plot]");
  const latest = figure.querySelector("[data-latest]");
  const { name, unit, decimals } = figure.dataset;
  const write = (value) => `${value.toFixed(decimals)}${unit ? ` ${unit}` : ""}`;
  const { low, high } = data;
  const points = data.points.map(([time, value]) => ({
    label: time.slice(0, 16),
    time: new Date(time.replace(" ", "T")).getTime(),
    value,
    out: (low !== null && value < low) || (high !== null && value > high),
  }));
  plot.replaceChildren();
  latest.replaceChildren();
  if (!points.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "No readings yet";
    plot.append(empty);
    return;
  }
  const last = points[points.length - 1];
  const number = document.createElement("strong");
  number.textContent = write(last.value);
  const state = document.createElement("span");
  const alarm = figure.dataset.measure === "dissolved_oxygen" ? "danger" : "warning";
  state.className = `badge ${last.out ? alarm : "success"}`;
  state.textContent = !last.out ? "Within limits" : low !== null && last.value < low ? "Too low" : "Too high";
  const when = document.createElement("span");
  when.textContent = `Latest: ${last.label}`;
  latest.append(number, when, state);

  const width = plot.clientWidth;
  if (!width) return; // not on the screen yet; the observer below draws it later
  const height = plot.clientHeight;
  const box = { left: 32, right: width - 56, top: 8, bottom: height - 28 };
  // The limits are always inside the picture, also when every value is safe.
  const values = [...points.map((p) => p.value), low, high].filter((v) => v !== null);
  const pad = (Math.max(...values) - Math.min(...values)) * 0.12 || 1;
  const bottom = Math.min(...values) - pad;
  const top = Math.max(...values) + pad;
  const first = points[0].time;
  const span = last.time - first;
  const x = (time) =>
    span
      ? box.left + 24 + ((time - first) / span) * (box.right - box.left - 48)
      : (box.left + box.right) / 2;
  const y = (value) => box.bottom - ((value - bottom) / (top - bottom)) * (box.bottom - box.top);

  const outside = points.filter((p) => p.out).length;
  const svg = svgElement("svg", {
    width, height, role: "img",
    "aria-label": `Line chart of ${name}: ${points.length} readings, latest ${write(last.value)}, ${outside} outside the limits`,
  });
  const safeTop = high === null ? box.top : y(high);
  const safeBottom = low === null ? box.bottom : y(low);
  svg.append(
    svgElement("rect", {
      class: "safe", x: box.left, y: safeTop, width: box.right - box.left, height: safeBottom - safeTop,
    })
  );

  const axis = niceTicks(bottom, top);
  for (const tick of axis.ticks) {
    svg.append(
      svgElement("line", { class: "grid", x1: box.left, x2: box.right, y1: y(tick), y2: y(tick) }),
      svgElement("text", { x: box.left - 8, y: y(tick) + 4, "text-anchor": "end" }, tick.toFixed(axis.decimals))
    );
  }
  for (const [limit, word] of [[low, "min"], [high, "max"]]) {
    if (limit === null) continue;
    svg.append(
      svgElement("line", { class: "limit", x1: box.left, x2: box.right, y1: y(limit), y2: y(limit) }),
      svgElement("text", { class: "limit-label", x: box.right + 8, y: y(limit) + 4 }, `${word} ${limit}`)
    );
  }
  // One date for each day, skipping those that would touch the one before.
  let free = -Infinity;
  let shownDay = "";
  for (const point of points) {
    const day = point.label.slice(0, 10);
    if (day === shownDay || x(point.time) < free) continue;
    svg.append(svgElement("text", { x: x(point.time), y: height - 6, "text-anchor": "middle" }, shortDate(point.time)));
    free = x(point.time) + 52;
    shownDay = day;
  }

  const path = points.map((p) => `${x(p.time)},${y(p.value)}`).join(" ");
  const cursor = svgElement("line", { class: "cursor", y1: box.top, y2: box.bottom, visibility: "hidden" });
  svg.append(svgElement("polyline", { class: "line", points: path }), cursor);
  let labelled = -Infinity;
  for (const point of points) {
    const cx = x(point.time);
    const cy = y(point.value);
    svg.append(
      point.out
        ? svgElement("path", { class: "point out", d: `M${cx} ${cy - 8}l8 8-8 8-8-8Z` })
        : svgElement("circle", { class: "point", cx, cy, r: point === last ? 6 : 4 })
    );
    // Values outside the limits are written down, unless they would overlap.
    if (point.out && cx - labelled > 40) {
      const above = cy - 13 > box.top + 8;
      svg.append(
        svgElement("text", { class: "out-label", x: cx, y: above ? cy - 13 : cy + 23, "text-anchor": "middle" }, point.value.toFixed(decimals))
      );
      labelled = cx;
    }
  }

  const tip = document.createElement("div");
  tip.className = "plot-tip";
  tip.hidden = true;
  svg.addEventListener("pointermove", (event) => {
    const mouse = event.clientX - svg.getBoundingClientRect().left;
    const distance = (point) => Math.abs(x(point.time) - mouse);
    const near = points.reduce((a, b) => (distance(b) < distance(a) ? b : a));
    const cx = x(near.time);
    cursor.setAttribute("x1", cx);
    cursor.setAttribute("x2", cx);
    cursor.setAttribute("visibility", "visible");
    const value = document.createElement("strong");
    value.textContent = write(near.value) + (near.out ? ", outside the limits" : "");
    tip.replaceChildren(value, near.label);
    tip.hidden = false;
    const half = tip.offsetWidth / 2;
    tip.style.left = `${Math.min(Math.max(cx, half), width - half)}px`;
    // Below the point when the point is near the top.
    tip.style.top = y(near.value) < 64 ? `${y(near.value) + 16}px` : "0";
  });
  svg.addEventListener("pointerleave", () => {
    tip.hidden = true;
    cursor.setAttribute("visibility", "hidden");
  });
  plot.append(svg, tip);
}

const chartForm = document.querySelector("form[data-charts]");
if (chartForm) {
  const figures = [...document.querySelectorAll("[data-measure]")];
  // By name: the pond search box has the id "pond", so elements.pond would find both.
  const select = chartForm.querySelector('select[name="pond"]');
  let data = null;

  const draw = () => {
    if (data) for (const figure of figures) drawChart(figure, data[figure.dataset.measure]);
  };
  const load = async () => {
    const pond = select.value;
    try {
      const answer = await fetch(chartForm.dataset.charts.replace("/0.json", `/${pond}.json`));
      if (!answer.ok) throw new Error(answer.status);
      const result = await answer.json();
      if (pond !== select.value) return; // another pond was chosen meanwhile
      data = result;
      draw();
    } catch {
      if (pond !== select.value) return;
      data = null;
      for (const figure of figures) {
        figure.querySelector("[data-latest]").textContent = "";
        figure.querySelector("[data-plot]").textContent =
          "The chart could not be loaded. Reload the page to try again.";
      }
    }
  };
  const showChoice = () => {
    const pond = select.value;
    for (const tile of document.querySelectorAll("[data-pond]")) {
      if (tile.dataset.pond === pond) tile.setAttribute("aria-current", "true");
      else tile.removeAttribute("aria-current");
    }
    const link = document.querySelector("[data-readings-link]");
    const url = new URL(link.href);
    url.searchParams.set("pond", pond);
    link.href = url;
    load();
  };
  const choose = () => {
    // Reloading or sharing the address keeps the chosen pond.
    history.replaceState(null, "", `?pond=${select.value}`);
    showChoice();
  };

  select.addEventListener("change", choose);
  chartForm.addEventListener("submit", (event) => event.preventDefault());
  for (const tile of document.querySelectorAll("[data-pond]")) {
    tile.addEventListener("click", (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey) return; // a new tab
      event.preventDefault();
      select.value = tile.dataset.pond;
      select.dispatchEvent(new Event("change")); // runs choose() and updates the search box
      const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
      document.getElementById("trends-h").scrollIntoView({ behavior: calm ? "auto" : "smooth" });
    });
  }
  // Draw again when the space changes, also when a hidden page gets its size.
  let drawnWidth = 0;
  new ResizeObserver(([entry]) => {
    if (entry.contentRect.width === drawnWidth) return;
    drawnWidth = entry.contentRect.width;
    draw();
  }).observe(figures[0].querySelector("[data-plot]"));
  showChoice();
}

/* ---------- Search, sort and pages for short lists (Ponds, Users) ---------- */

function improveTable(table) {
  const body = table.tBodies[0];
  const name = table.dataset.table;
  const rows = [...body.rows].filter((row) => !row.querySelector("[colspan]"));
  if (!rows.length) return;
  let page = 1;

  // Beside the other controls when the page has some, else above the table.
  let tools = document.querySelector("[data-toolbar]");
  if (!tools) {
    tools = document.createElement("div");
    tools.className = "filters";
    table.parentElement.before(tools);
  }
  tools.insertAdjacentHTML(
    "beforeend",
    `<div class="field"><label for="search">Search</label>` +
      `<input id="search" type="search" autocomplete="off"></div>`
  );
  const pager = document.createElement("nav");
  pager.className = "pager";
  pager.setAttribute("aria-label", "Pages");
  pager.innerHTML =
    `<span role="status"></span><span class="pager-links">` +
    `<button type="button" class="secondary">Previous</button><span></span>` +
    `<button type="button" class="secondary">Next</button></span>`;
  table.parentElement.after(pager);
  const search = tools.querySelector("input");
  const [status, links] = pager.children;
  const [previous, pageText, next] = links.children;

  // Search the visible columns only, not the words Edit and Delete.
  const searchText = new Map(
    rows.map((row) => [
      row,
      [...row.cells]
        .filter((cell) => !cell.classList.contains("actions"))
        .map((cell) => cell.textContent.toLowerCase().replace(/\s+/g, " "))
        .join(" "),
    ])
  );

  const draw = () => {
    const words = search.value.trim().toLowerCase().replace(/\s+/g, " ");
    const found = rows.filter((row) => searchText.get(row).includes(words));
    const pages = Math.max(Math.ceil(found.length / ROWS_PER_PAGE), 1);
    page = Math.min(Math.max(page, 1), pages);
    const start = (page - 1) * ROWS_PER_PAGE;
    const shown = found.slice(start, start + ROWS_PER_PAGE);
    body.replaceChildren(...shown);
    status.textContent = found.length
      ? `Showing ${start + 1}–${start + shown.length} of ${found.length}`
      : `No ${name} match “${search.value.trim()}”`;
    links.style.display = pages === 1 ? "none" : "";
    pageText.textContent = `Page ${page} of ${pages}`;
    previous.disabled = page === 1;
    next.disabled = page === pages;
  };

  search.addEventListener("input", () => { page = 1; draw(); });
  previous.addEventListener("click", () => { page -= 1; draw(); });
  next.addEventListener("click", () => { page += 1; draw(); });

  const valueOf = (row, column) => {
    const cell = row.cells[column];
    return cell.dataset.sort ?? cell.textContent.trim();
  };
  for (const head of table.querySelectorAll("th[data-sortable]")) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "sort";
    button.textContent = head.textContent;
    head.replaceChildren(button);
    button.addEventListener("click", () => {
      const down = head.getAttribute("aria-sort") === "ascending";
      for (const other of head.parentElement.cells) other.removeAttribute("aria-sort");
      head.setAttribute("aria-sort", down ? "descending" : "ascending");
      // numeric: Pond 2 comes before Pond 10.
      rows.sort((a, b) =>
        valueOf(a, head.cellIndex).localeCompare(valueOf(b, head.cellIndex), "en", { numeric: true })
      );
      if (down) rows.reverse();
      page = 1;
      draw();
    });
  }
  draw();
}
document.querySelectorAll("table[data-table]").forEach(improveTable);

/* On a phone the rows are drawn as cards. Browsers then stop announcing them as
   a table, so say it explicitly. */
for (const table of document.querySelectorAll("table.cards")) {
  table.setAttribute("role", "table");
  table.querySelectorAll("thead, tbody").forEach((part) => part.setAttribute("role", "rowgroup"));
  table.querySelectorAll("tr").forEach((row) => row.setAttribute("role", "row"));
  table.querySelectorAll("th").forEach((cell) => cell.setAttribute("role", "columnheader"));
  table.querySelectorAll("td").forEach((cell) => cell.setAttribute("role", "cell"));
}

/* ---------- Reading form checks ---------- */

// The limits are the min, max, step and data-warn-* of each box. The server
// writes them from MEASURE_RULES in pipeline/validate.py, so no number is
// repeated here. The server checks the hard limits again after sending.
const readingForm = document.querySelector("form[data-reading-form]");
if (readingForm) {
  // Our messages under each box replace the browser's own bubbles.
  readingForm.noValidate = true;
  const measures = [...readingForm.querySelectorAll('input[type="number"]')];
  const withUnit = (number, unit) => (unit ? `${number} ${unit}` : `${number}`);

  // The reason the value cannot be saved, or "" when it can.
  const problemOf = (input) => {
    const name = input.dataset.label;
    // Letters in a number box give an empty value with badInput set.
    if (input.validity.badInput) return `${name} must be a number.`;
    const text = input.value.trim();
    // Empty is never read as 0.
    if (text === "") return `${name} is required.`;
    const value = Number(text);
    if (!Number.isFinite(value)) return `${name} must be a number.`;
    if (value < Number(input.min) || value > Number(input.max)) {
      return `${name} must be from ${input.min} to ${withUnit(input.max, input.dataset.unit)}.`;
    }
    if (input.validity.stepMismatch) {
      const decimals = (input.step.split(".")[1] || "").length;
      return decimals
        ? `${name} can have at most ${decimals} decimal${decimals === 1 ? "" : "s"}.`
        : `${name} must be a whole number.`;
    }
    return "";
  };

  // A note for a value that is allowed but unusual, or "".
  const warningOf = (input) => {
    const { label, unit, warnBelow, warnAbove } = input.dataset;
    const value = Number(input.value);
    if (warnBelow !== "" && value < Number(warnBelow)) {
      return `${label} ${withUnit(input.value, unit)} is unusually low (below ${withUnit(warnBelow, unit)}). Check it; it can still be saved.`;
    }
    if (warnAbove !== "" && value > Number(warnAbove)) {
      return `${label} ${withUnit(input.value, unit)} is unusually high (above ${withUnit(warnAbove, unit)}). Check it; it can still be saved.`;
    }
    return "";
  };

  const setText = (box, text) => {
    box.hidden = !text;
    box.querySelector("span").textContent = text;
  };

  // Show the error and the warning of one box, and link them to it.
  const show = (input, problem, warning) => {
    const error = document.getElementById(`${input.id}-error`);
    const note = document.getElementById(`${input.id}-warning`);
    setText(error, problem);
    setText(note, warning);
    if (problem) input.setAttribute("aria-invalid", "true");
    else input.removeAttribute("aria-invalid");
    input.classList.toggle("is-unusual", Boolean(warning));
    const ids = [`${input.id}-hint`];
    if (problem) ids.push(error.id);
    if (warning) ids.push(note.id);
    input.setAttribute("aria-describedby", ids.join(" "));
  };

  const check = (input) => {
    const problem = problemOf(input);
    show(input, problem, problem ? "" : warningOf(input));
    return problem;
  };

  for (const input of measures) {
    // While typing, a new error waits until the box is left, but an error
    // already shown goes away as soon as the value is right.
    input.addEventListener("input", () => {
      const problem = problemOf(input);
      const shown = input.getAttribute("aria-invalid") === "true";
      show(input, shown ? problem : "", problem ? "" : warningOf(input));
    });
    input.addEventListener("blur", () => check(input));
    // Values from the server (editing, or a form sent back) get their warnings.
    if (input.value !== "" && !input.hasAttribute("aria-invalid")) check(input);
  }

  readingForm.addEventListener("submit", (event) => {
    // The pond and the date keep the browser's own check.
    const other = [...readingForm.elements].find(
      (element) => !measures.includes(element) && !element.checkValidity(),
    );
    const firstBad = measures.filter((input) => check(input))[0];
    if (other) {
      event.preventDefault();
      other.reportValidity();
    } else if (firstBad) {
      event.preventDefault();
      firstBad.focus();
    }
  });

  // After the server sent the form back, start at the first box to fix.
  readingForm.querySelector('[aria-invalid="true"]')?.focus();
}

/* ---------- Report and pipeline ---------- */

document.querySelector("[data-print]")?.addEventListener("click", () => window.print());

// The server answers when the run is finished, so "running" is shown here.
document.querySelector("form[data-run]")?.addEventListener("submit", (event) => {
  const button = event.target.querySelector("button");
  button.disabled = true;
  button.textContent = "Running…";
  for (const status of document.querySelectorAll("[data-stage-status]")) {
    status.innerHTML = '<span class="badge accent">Running…</span>';
  }
});
