// The charts on the dashboard, and the cases behind the part that was clicked.
// A click picks a part ("stage: booked"). Several picks have to fit together. The charts keep showing everything, so
// that what was not picked can still be compared; the list shows only the cases that fit.

const FEW = 20; // cases in the list at first
const tips = new WeakMap(); // a mark -> [its title, rows of [name, value, stage]]
const count = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const total = (stages) => STAGES.reduce((sum, name) => sum + stages[name], 0);

// -- the names of what can be picked --------------------------------------------------------

const dateText = (iso, options) => new Date(`${iso}T00:00`).toLocaleDateString("en-IN", options);
function dayName(value, long) {
  const [from, to] = value.split("..");
  const short = { day: "numeric", month: "short" };
  return from === to || !to ? dateText(from, long ? { weekday: "short", ...short } : short) : long ? `${dateText(from, short)} to ${dateText(to, short)}` : dateText(from, short);
}
const hourName = (hour) => `${hour % 12 || 12} ${hour % 24 < 12 ? "am" : "pm"}`;
const timeName = (value) => { const [day, slot] = value.split("-").map(Number); return `${WEEKDAYS[day]} ${hourName(slot * 2)} to ${hourName(slot * 2 + 2)}`; };
const PICK = { // what can be picked: its name, and the name of a value
  day: ["Day", (v) => dayName(v, true)], stage: ["Now", (v) => STAGE[v]], reply: ["Answered", (v) => REPLY[v][1]], time: ["First answer", timeName],
  why: ["Needed a person", (v) => label(WHY, v)], reason: ["Reason", (v) => label(REASON, v)], language: ["Language", (v) => label(LANGUAGE, v)],
  outcome: ["Parcel", (v) => label(OUTCOME, v)], brand: ["Brand", String], city: ["City", String], pincode: ["Pincode", String],
};

// -- picking ----------------------------------------------------------------------------------

function pick(changes) { // the same again takes it away
  const again = Object.entries(changes).every(([by, value]) => view.picks[by] === value);
  if (!again) { view.picks = { ...view.picks, ...changes }; return picked(); }
  const left = { ...view.picks };
  Object.keys(changes).forEach((by) => delete left[by]);
  view.picks = left;
  return picked();
}

function picked() {
  view.cases = FEW;
  markPicks();
  $("cases").classList.add("loading");
  $("cases-list").scrollTop = 0;
  const { top, bottom } = $("cases").getBoundingClientRect();
  if (top > innerHeight - 160 || bottom < 160) $("cases").scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  return refresh();
}

// What is picked stays strong, and the rest of the same chart steps back.
function markPicks() {
  document.querySelectorAll("#dashboard [data-by]").forEach((mark) => mark.setAttribute("aria-pressed", String(view.picks[mark.dataset.by] === mark.dataset.value)));
  document.querySelectorAll("#dashboard .marks").forEach((marks) => marks.classList.toggle("picking", Boolean(marks.querySelector('[data-by][aria-pressed="true"]'))));
  document.querySelectorAll("#dashboard [data-stage]").forEach((part) => part.classList.toggle("off", Boolean(view.picks.stage) && view.picks.stage !== part.dataset.stage));
  draw($("chips"), view.picks, () => {
    const picks = Object.entries(view.picks).filter(([by]) => PICK[by]);
    return [...picks.map(([by, value]) => el("button", { class: "chip", "data-key": `chip-${by}`, title: "Take this away", onclick: () => pick({ [by]: value }) },
      el("span", { text: `${PICK[by][0]}: ${PICK[by][1](value)}` }), icon("close"))),
    picks.length > 1 && el("button", { class: "link small", "data-key": "chips-all", text: "Clear all", onclick: () => { view.picks = {}; picked(); } })];
  });
  $("chips").hidden = !Object.keys(view.picks).length;
}

// A part of a chart. With a keyboard, Tab goes to the chart and the arrows walk its parts.
function mark(by, value, text, tip, options, ...children) {
  const node = el("button", { type: "button", "data-by": by, "data-value": value, "data-key": `${by}-${value}`, "aria-label": text, "aria-pressed": "false", ...options,
    onclick: (event) => { const { stage } = event.target.closest("[data-stage]")?.dataset || {}; pick({ [by]: value, ...(stage && { stage }) }); } }, ...children);
  tips.set(node, tip);
  return node;
}
function walkable(marks) {
  marks.forEach((node, n) => { node.tabIndex = n ? -1 : 0; });
  return marks;
}

const stageRows = (stages) => STAGES.map((name) => [STAGE[name], stages[name], name]);
const spoken = (stages) => STAGES.filter((name) => stages[name]).map((name) => `${STAGE[name].toLowerCase()} ${stages[name]}`).join(", ");
function stack(stages) { // the parts of one bar, always in the same order
  return el("span", { class: "stack" }, ...STAGES.filter((name) => stages[name]).map((name) => {
    const part = el("i", { class: `s-${name}`, "data-stage": name });
    part.style.flexGrow = stages[name];
    return part;
  }));
}
function legend(stages) {
  return el("div", { class: "legend marks", role: "group", "aria-label": "Show only" }, ...STAGES.map((name) => el("button", { type: "button", "data-by": "stage", "data-value": name, "data-key": `stage-${name}`, "aria-pressed": "false",
    onclick: () => pick({ stage: name }) }, el("i", { class: `key s-${name}` }), el("span", { text: STAGE[name] }), el("b", { text: stages[name] }))));
}
const none = (text = "Nothing to draw yet.") => [el("p", { class: "soft", text })];
const table = (head, rows) => [el("table", {}, el("thead", {}, el("tr", {}, ...head.map((text, n) => el("th", { scope: "col", class: n ? "number" : "", text })))),
  el("tbody", {}, ...rows.map(([name, ...cells]) => el("tr", {}, el("th", { scope: "row", text: name }), ...cells.map((text) => el("td", { class: "number", text }))))))];

// -- the charts -------------------------------------------------------------------------------

function ticks(most) { // round numbers, and only whole cases
  const step = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000, 1e4, 2e4, 5e4, 1e5].find((size) => most / size <= 4) || most;
  return Array.from({ length: Math.ceil(most / step) + 1 }, (_, n) => n * step);
}

function drawDays(days) {
  const all = Object.fromEntries(STAGES.map((name) => [name, days.reduce((sum, day) => sum + day.stages[name], 0)]));
  $("days-title").textContent = days.length && days[0].from !== days[0].to ? "Cases by week" : "Cases by day";
  draw($("day-legend"), all, () => days.length ? [legend(all)] : []);
  draw($("by-day"), [days, view.scale], () => {
    if (!days.length) return none();
    const share_ = view.scale === "share";
    const marks = share_ ? [0, 25, 50, 75, 100] : ticks(Math.max(1, ...days.map((day) => total(day.stages))));
    const top = marks.at(-1), every = Math.ceil(days.length / (innerWidth < 760 ? 4 : 7));
    const at = (node, value) => { node.style.bottom = `${(100 * value) / top}%`; return node; };
    const columns = days.map((day, n) => {
      const cases = total(day.stages), value = `${day.from}..${day.to}`, name = dayName(value, true);
      const bar_ = stack(day.stages);
      bar_.style.height = `${cases && (share_ ? 100 : (100 * cases) / top)}%`;
      return mark("day", value, `${name}: ${count(cases, "case")}${cases ? `. ${spoken(day.stages)}` : ""}`, [name, stageRows(day.stages), cases], { class: "column" }, bar_,
        (days.length - 1 - n) % every === 0 && el("span", { class: "tick", text: dayName(value) }));
    });
    return [el("div", { class: "axis", "aria-hidden": "true" }, ...marks.map((value) => at(el("span", { text: share_ ? `${value}%` : value }), value))),
      el("div", { class: "area marks", role: "group", "aria-label": "Cases by day" }, ...marks.map((value) => at(el("i", { class: "line" }), value)), ...walkable(columns))];
  });
  draw($("by-day-table"), days, () => days.length ? table(["Day", "Cases", ...STAGES.map((name) => STAGE[name])], days.map((day) => [dayName(`${day.from}..${day.to}`, true), total(day.stages), ...STAGES.map((name) => day.stages[name])])) : none());
}

function drawReplies(replies) {
  const all = replies.reduce((sum, one) => sum + one.customers, 0);
  draw($("replies"), replies, () => {
    if (!all) return none("Nobody was written to yet.");
    const most = Math.max(...replies.map((one) => one.customers));
    return [el("div", { class: "area marks", role: "group", "aria-label": "How fast they answer" }, ...walkable(replies.map(({ name, customers }) => {
      const bar_ = el("span", { class: `stack${name === "never" ? " s-none" : ""}` });
      bar_.style.height = `${(100 * customers) / most}%`;
      return mark("reply", name, `${REPLY[name][1]}: ${count(customers, "customer")}, ${share(customers, all)}%`, [REPLY[name][1], [["Customers", customers], ["Of all written to", `${share(customers, all)}%`]]], { class: "column" },
        el("b", { text: customers }), bar_, el("span", { class: "tick", text: REPLY[name][0] }));
    })))];
  });
  draw($("replies-table"), replies, () => table(["First answer", "Customers", "Share"], replies.map(({ name, customers }) => [REPLY[name][1], customers, `${share(customers, all)}%`])));
}

function drawTimes(times) {
  const most = Math.max(0, ...Object.values(times));
  const slots = Array.from({ length: 12 }, (_, slot) => slot);
  draw($("times"), times, () => {
    if (!most) return none("Nobody answered yet.");
    const cells = [];
    const rows = WEEKDAYS.map((day, d) => el("div", { class: "week-row" }, el("span", { class: "tick", text: day }), ...slots.map((slot) => {
      const value = `${d}-${slot}`, customers = times[value] || 0;
      if (!customers) return el("i", { class: "cell" });
      const cell = mark("time", value, `${timeName(value)}: ${count(customers, "customer")}`, [timeName(value), [["First answers", customers]]], { class: `cell h${Math.ceil((5 * customers) / most)}` });
      cells.push(cell);
      return cell;
    })));
    walkable(cells);
    return [el("div", { class: "heat marks", role: "group", "aria-label": "When they first answer" }, ...rows,
      el("div", { class: "week-row hours", "aria-hidden": "true" }, el("span"), ...slots.map((slot) => el("span", { class: "tick", text: slot % 3 ? "" : hourName(slot * 2) })))),
    el("p", { class: "scale soft small", "aria-hidden": "true" }, "1", ...[1, 2, 3, 4, 5].map((n) => el("i", { class: `cell h${n}` })), `${most} customers`)];
  });
  draw($("times-table"), times, () => table(["", ...slots.map((slot) => hourName(slot * 2))], WEEKDAYS.map((day, d) => [day, ...slots.map((slot) => times[`${d}-${slot}`] || 0)])));
}

function drawGroups(groups, stagesOf, by) {
  draw($("by-group"), [by, groups, stagesOf], () => groups.length ? [el("div", { class: "groups marks", role: "group", "aria-label": `Results by ${by}` }, ...walkable(groups.map(({ name, customers }) => {
    const stages = stagesOf[name], text = PICK[by][1](name);
    return mark(by, name, `${text}: ${count(customers, "case")}. ${spoken(stages)}`, [text, stageRows(stages), customers], { class: "group" }, el("span", { class: "name", text }), stack(stages), el("b", { text: customers }));
  })))] : []);
  markPicks();
}

// -- what stands out -----------------------------------------------------------------------------

const FOUND = {
  speed: ({ median, hour_percent: hour }) => [`${duration(median)}`, `is the middle time to a first answer. ${hour === 100 ? "All" : `${hour}%`} of those who answered did it within an hour.`],
  gap: ({ by, name, percent, others_percent: others }) => [`${percent}%`, `of the settled “${PICK[by][1](name)}” cases were delivered or have a new day booked. All others: ${others}%.`],
  silent: ({ customers, percent }) => [`${customers}`, `customers have not answered. That is ${percent}% of those we wrote to.`],
  failed_again: ({ customers }) => [`${customers}`, `${customers === 1 ? "parcel" : "parcels"} failed again after a new booking.`],
};
function drawFound(found) {
  $("stands-out").hidden = !found.length;
  draw($("found"), found, () => found.map((one, n) => {
    const [strong, text] = FOUND[one.kind](one);
    const picks = Object.fromEntries(one.pick.map((p) => [p.slice(0, p.indexOf(":")), p.slice(p.indexOf(":") + 1)]));
    return el(one.pick.length ? "button" : "div", { class: "found", "data-key": one.pick.length && `found-${n}`, onclick: one.pick.length ? () => { view.picks = {}; pick(picks); } : undefined },
      el("b", { text: strong }), el("span", { text }), one.pick.length && el("span", { class: "go small", text: "Show the cases" }));
  }));
}

// -- the cases ------------------------------------------------------------------------------------

function drawCases({ total: all, cases }) {
  const some = Object.keys(view.picks).length;
  $("cases").classList.remove("loading");
  $("cases-count").textContent = all ? count(all, "case") : "";
  draw($("cases-list"), [cases.map((c) => [c, minutesLate(c)]), all, some], () => cases.length ? [
    ...cases.map((c) => el("a", { class: "case", href: `#${c.id}`, "data-key": `case-${c.id}` },
      el("span", { class: "case-head" }, el("strong", { text: `${c.name || "Customer"}, ${c.brand}` }), caseTag(c)),
      el("span", { class: "story", text: c.story.text }), el("span", { class: "next", text: c.story.next }))),
    all > cases.length && el("div", { class: "more" }, el("span", { text: `Showing ${cases.length} of ${all}` }),
      cases.length < 200 && el("button", { "data-key": "more-cases", text: "Show more", onclick: (event) => { view.cases = Math.min(200, view.cases + 40); event.currentTarget.disabled = true; refresh(); } })),
  ] : [el("div", { class: "nothing" }, el("strong", { text: some ? "No case fits all of these" : "No cases yet" }), el("span", { text: some ? "Take one of them away." : "Each case is told here in a few sentences." }))]);
}

function drawCharts(charts) {
  const { days, replies, times, stands_out: found } = drawCharts.last = charts;
  drawFound(found);
  drawDays(days);
  drawReplies(replies);
  drawTimes(times);
  markPicks();
}

// -- the note beside the pointer, and the arrow keys ------------------------------------------------

function showTip(node, x, y) {
  const [title, rows, all] = tips.get(node);
  $("tip").replaceChildren(el("strong", { text: title }), ...rows.map(([name, value, stage]) => el("span", {}, el("i", { class: stage ? `key s-${stage}` : "" }), el("span", { text: name }), el("b", { text: value }))),
    all !== undefined && el("span", { class: "sum" }, el("i"), el("span", { text: "Cases" }), el("b", { text: all })));
  $("tip").hidden = false;
  const { width, height } = $("tip").getBoundingClientRect();
  $("tip").style.left = `${Math.max(8, x + 16 + width > innerWidth - 8 ? x - width - 16 : x + 16)}px`;
  $("tip").style.top = `${Math.max(8, Math.min(innerHeight - height - 8, y - height / 2))}px`;
  showTip.node = node;
}
function showTipBeside(node) {
  const { right, top, height } = node.getBoundingClientRect();
  showTip(node, right, top + height / 2);
}
function hideTip() { $("tip").hidden = true; }

$("dashboard").addEventListener("pointermove", (event) => {
  const node = event.pointerType !== "touch" && event.target.closest("[data-by]");
  if (node && tips.has(node)) showTip(node, event.clientX, event.clientY); else hideTip();
});
$("dashboard").addEventListener("pointerleave", hideTip);
$("dashboard").addEventListener("scroll", () => { // Tab scrolls to a chart after it has the focus, and its note has to stay
  const node = document.activeElement;
  if (!$("tip").hidden && tips.has(node) && node.matches(":focus-visible")) showTipBeside(node); else hideTip();
}, { passive: true });
$("dashboard").addEventListener("focusout", hideTip);
$("dashboard").addEventListener("focusin", ({ target }) => {
  if (!tips.has(target)) return;
  target.closest(".marks").querySelectorAll('[tabindex="0"]').forEach((node) => { node.tabIndex = -1; });
  target.tabIndex = 0;
  if (target.matches(":focus-visible")) showTipBeside(target);
});
$("dashboard").addEventListener("keydown", (event) => {
  if (event.key === "Escape") hideTip();
  if (!tips.has(event.target)) return;
  const marks = [...event.target.closest(".marks").querySelectorAll("[data-by]")], here = marks.indexOf(event.target);
  const sideways = { ArrowRight: 1, ArrowLeft: -1 }[event.key], upright = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  let next = marks[here + (sideways || upright || 0)];
  if (upright && event.target.dataset.by === "time") { // to the closest answer time above or below
    const [day, slot] = event.target.dataset.value.split("-").map(Number);
    const away = (node) => { const [d, s] = node.dataset.value.split("-").map(Number); return (d - day) * upright > 0 ? (d - day) * upright * 100 + Math.abs(s - slot) : Infinity; };
    next = marks.filter((node) => away(node) < Infinity).sort((a, b) => away(a) - away(b))[0];
  }
  if (event.key === "Home") next = marks[0];
  if (event.key === "End") next = marks.at(-1);
  if (!next || !(sideways || upright || event.key === "Home" || event.key === "End")) return;
  event.preventDefault();
  next.focus();
});
