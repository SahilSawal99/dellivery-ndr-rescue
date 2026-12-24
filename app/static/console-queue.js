// The list of conversations, with its tabs and filters.
function drawTabs(m) {
  const total = Object.values(m.status).reduce((a, b) => a + b, 0);
  draw($("tabs"), [m.status, view.status], () => [["", "All", total], ...Object.entries(STATUS).map(([key, name]) => [key, name, m.status[key]])]
    .filter(([key, , count]) => count || !key || key === "needs_desk" || key === view.status).map(([key, name, count]) =>
    el("button", { "data-key": `tab-${key}`, "aria-pressed": String(view.status === key), class: key === "needs_desk" && count ? "alert" : "",
      onclick: () => { view.status = key; drawTabs(m); reload(); } }, document.createTextNode(name), el("b", { text: count }))));
}

function drawList({ total, conversations, brands }) {
  if ($("brand").dataset.version !== String(brands)) {
    $("brand").dataset.version = String(brands);
    fill($("brand"), "All brands", Object.fromEntries(brands.map((b) => [b, b])));
  }
  const who = { customer: "Customer: ", desk: "Desk: ", agent: "" };
  draw($("list"), [conversations.map((c) => [c, ago(c.updated_at)]), total, view.id], () => conversations.length ? [
    ...conversations.map((c) => el("button", { class: "row", "data-key": c.id, "aria-current": String(c.id === view.id), onclick: () => { location.hash = c.id; } },
      el("span", {}, el("strong", { text: `${c.name || "Customer"}, ${c.brand}` }), el("time", { datetime: c.updated_at, text: ago(c.updated_at) })),
      el("span", { class: "last", text: c.last_message ? who[c.last_message.sender] + c.last_message.text : "No message sent" }),
      el("span", {}, el("span", { class: "small soft", text: `${label(REASON, c.reason)}, ${label(LANGUAGE, c.language)}` }), caseTag(c)))),
    total > conversations.length && el("div", { class: "more" }, el("span", { text: `Showing ${conversations.length} of ${total}` }),
      conversations.length < 1000 && el("button", { "data-key": "more", text: "Show more", onclick: (event) => { view.limit = Math.min(1000, view.limit + PAGE); event.currentTarget.disabled = true; refresh(); } })),
  ] : [el("div", { class: "nothing" }, el("strong", { text: view.status === "needs_desk" ? "Nobody is waiting" : "Nothing here" }),
    el("span", { text: view.status === "needs_desk" ? "The agent is handling every conversation." : view.only ? "No open case here." : view.source === "test" ? "Use “Try as a customer” to start one." : "Try another status or clear the filters." }))]);
}

const minutesLate = (c) => c.status === "needs_desk" && c.due_at ? Math.floor((Date.now() - new Date(c.due_at)) / 6e4) : -1;

function caseTag(c) {
  const late = minutesLate(c);
  const parcel = c.status === "resolved" && ["delivered", "out_for_delivery", "failed_again"].includes(c.outcome) && c.outcome;
  const urgent = c.status === "needs_desk" && c.priority === "high";
  return el("span", { class: `slip ${late >= 0 ? "late" : parcel || c.status}`, text: urgent && late < 0 ? "Urgent" : late >= 0 ? `Late by ${duration(late)}` : parcel ? OUTCOME[parcel] : label(STATUS, c.status) });
}
