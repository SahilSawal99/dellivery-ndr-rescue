// The list of conversations: its tabs, search and filters, and giving several cases to somebody.

const chosenMany = new Set();

const isPhone = (text) => /^\+?[\d\s()-]+$/.test(text) && /^(?:91|0)?[6-9]\d{9}$/.test(text.replace(/\D/g, ""));

// We keep no phone numbers, only a hash of each. So a full number is first turned into the same hash.
async function searchWords() {
  const text = $("search").value.trim();
  if (!isPhone(text)) return text;
  if (searchWords.phone !== text) Object.assign(searchWords, { key: (await api("/api/ops/phone-key", { phone: text })).key, phone: text });
  return searchWords.key;
}

function markFilters() {
  FILTERS.forEach((f) => $(f).classList.toggle("on", Boolean($(f).value)));
  $("clear").disabled = ![...FILTERS, "search"].some((f) => $(f).value);
}

function clearFilters() {
  [...FILTERS, "search"].forEach((f) => { $(f).value = ""; });
  markFilters();
}

function fillBrands(select, brands) { // what is chosen stays on the list, also when these days have none of it
  const names = [...new Set([...brands, select.value].filter(Boolean))].sort();
  if (select.dataset.version === String(names)) return;
  select.dataset.version = String(names);
  fill(select, "All brands", Object.fromEntries(names.map((b) => [b, b])));
}

function drawMany() {
  $("choose-many").hidden = !may("agent") || view.source === "demo";
  $("choose-many").setAttribute("aria-pressed", String(view.choosing));
  $("choose-many").textContent = view.choosing ? "Stop choosing" : "Give several cases to somebody";
  $("many").hidden = !view.choosing;
  $("many-count").textContent = chosenMany.size ? `${chosenMany.size} chosen` : "Pick cases below";
  $("many-give").disabled = !chosenMany.size;
  document.querySelectorAll(".row").forEach((row) => { if (view.choosing) row.setAttribute("aria-pressed", String(chosenMany.has(row.dataset.key))); else row.removeAttribute("aria-pressed"); });
}

function chooseMany(on) {
  view.choosing = on;
  chosenMany.clear();
  $("many-to").replaceChildren(...(me.workers || []).map((name) => el("option", { value: name, text: name === me.name ? `${name} (me)` : name })));
  drawMany();
}

const canGive = (c) => (c.status === "needs_desk" || c.status === "human") && c.source !== "demo";

function pickRow(c) {
  if (!view.choosing) { location.hash = c.id; return; }
  if (!canGive(c)) { toast("Only cases that are with people can be given to somebody.", "bad"); return; }
  if (!chosenMany.delete(c.id)) chosenMany.add(c.id);
  drawMany();
}

async function giveMany(event) {
  event.preventDefault();
  const ready = busy($("many-give"), "Giving...");
  try {
    const { assigned, not_assigned: left } = await api("/api/ops/conversations/assign-many", { ids: [...chosenMany], to: $("many-to").value });
    ready();
    if (left.length) toast(`${assigned.length} given, ${left.length} not: ${left[0].why}`, "bad"); else toast(`${assigned.length} given to ${$("many-to").value}.`);
    chooseMany(false);
    refresh();
  } catch (error) { ready(); failed(error); }
}
function drawTabs(m) {
  const total = Object.values(m.status).reduce((a, b) => a + b, 0);
  draw($("tabs"), [m.status, view.status], () => [["", "All", total], ...Object.entries(STATUS).map(([key, name]) => [key, name, m.status[key]])]
    .filter(([key, , count]) => count || !key || key === "needs_desk" || key === view.status).map(([key, name, count]) =>
    el("button", { "data-key": `tab-${key}`, "aria-pressed": String(view.status === key), class: key === "needs_desk" && count ? "alert" : "",
      onclick: () => { view.status = key; drawTabs(m); reload(); } }, document.createTextNode(name), el("b", { text: count }))));
}

function drawList({ total, conversations, brands }) {
  fillBrands($("brand"), brands);
  const filtered = !$("clear").disabled;
  const who = { customer: "Customer: ", desk: "Desk: ", agent: "" };
  const first = (conversations.find((c) => c.id === view.id) || conversations[0])?.id;
  draw($("list"), [view.skip, conversations.map((c) => [c, ago(c.updated_at), minutesLate(c)]), total, view.id, filtered], () => conversations.length ? [
    ...conversations.map((c) => el("button", { class: "row", "data-key": c.id, "aria-current": String(c.id === view.id), tabindex: c.id === first ? "0" : "-1", onclick: () => pickRow(c) },
      el("span", {}, el("strong", { text: `${c.name || "Customer"}, ${c.brand}` }), el("time", { datetime: c.updated_at, text: ago(c.updated_at) })),
      el("span", { class: "last", text: c.last_message ? who[c.last_message.sender] + c.last_message.text : "No message sent" }),
      el("span", {}, el("span", { class: "small soft", text: `${label(REASON, c.reason)}, ${label(LANGUAGE, c.language)}` }), caseTag(c)))),
    (total > conversations.length || view.skip > 0) && el("div", { class: "more" }, el("span", { text: `Showing ${view.skip ? `${view.skip + 1} to ${view.skip + conversations.length}` : conversations.length} of ${total}` }),
      view.skip > 0 && el("button", { "data-key": "back", text: "Back to the first", onclick: () => reload() }),
      conversations.length === 1000 && total > view.skip + 1000 && el("button", { "data-key": "next", text: "The next ones", onclick: () => { view.skip += 1000; view.limit = PAGE; refresh(); } }),
      conversations.length < 1000 && total > view.skip + conversations.length && el("button", { "data-key": "more", text: "Show more", onclick: (event) => { view.limit = Math.min(1000, view.limit + PAGE); event.currentTarget.disabled = true; refresh(); } })),
  ] : [el("div", { class: "nothing" }, el("strong", { text: filtered ? "Nothing fits these filters" : view.status === "needs_desk" ? "Nobody is waiting" : "Nothing here" }),
    el("span", { text: filtered ? "" : view.status === "needs_desk" ? "The agent is handling every conversation." : view.source === "test" ? "Use “Try as a customer” to start one." : "Try another status." }),
    filtered && el("button", { "data-key": "clear-too", text: "Clear the filters", onclick: () => { clearFilters(); reload(); } }))]);
  drawMany();
}

// Below 0 while there is still time, null if nobody is waited for.
const minutesLate = (c) => c.status === "needs_desk" && c.due_at ? Math.floor((Date.now() - new Date(c.due_at)) / 6e4) : null;

function caseTag(c) {
  const minutes = minutesLate(c), late = minutes ?? -1;
  const parcel = c.status === "resolved" && ["delivered", "out_for_delivery", "failed_again"].includes(c.outcome) && c.outcome;
  const urgent = c.status === "needs_desk" && c.priority === "high";
  return el("span", { class: `slip ${late >= 0 ? "late" : parcel || c.status}`, title: minutes === null ? undefined : `A person should answer by ${clock(c.due_at)}`, text: minutes !== null && late < 0 ? `${urgent ? "Urgent, " : ""}${duration(-minutes)} left` : urgent && late < 0 ? "Urgent" : late >= 0 ? `Late by ${duration(late)}` : parcel ? OUTCOME[parcel] : label(STATUS, c.status) });
}
