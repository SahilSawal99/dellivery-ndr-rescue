const STATUS = { needs_desk: "Needs a person", human: "With the desk", waiting: "In progress", resolved: "Resolved", closed: "Closed", opted_out: "Opted out" };
const REASON = { CUSTOMER_NOT_REACHABLE: "Not reachable", ADDRESS_ISSUE: "Address problem", FUTURE_DELIVERY_REQUESTED: "Asked for later", CUSTOMER_REFUSED: "Refused", COD_NOT_READY: "Cash not ready" };
const LANGUAGE = { en: "English", hinglish: "Hinglish", hi: "Hindi", ta: "Tamil" };
const EVENT = {
  NDR_RECEIVED: "Delivery failed", CUSTOMER_CONTACTED: "Customer contacted", REMINDER_SENT: "Reminder sent",
  TMS_REATTEMPT_OK: "Re-attempt booked", TMS_ADDRESS_OK: "Address updated", TMS_PREPAID_OK: "Switched to online payment",
  TMS_RTO_OK: "Return confirmed", TMS_OPT_OUT_OK: "Opt-out sent to the TMS",
  TMS_REATTEMPT_REJECTED: "TMS refused the re-attempt", TMS_ADDRESS_REJECTED: "TMS refused the address", TMS_PREPAID_REJECTED: "TMS refused the payment change", TMS_RTO_REJECTED: "TMS refused the return",
  DESK_TOOK_OVER: "Desk took over", DESK_HANDED_BACK: "Handed back to the agent", DESK_RESOLVED: "Marked resolved by the desk",
  CONVERSATION_NEEDS_DESK: "Passed to the desk", CONVERSATION_RESOLVED: "Resolved", CONVERSATION_CLOSED: "Closed politely",
  CONVERSATION_WAITING: "Conversation reopened", CONVERSATION_OPTED_OUT: "Customer opted out",
};
const FILTERS = ["status", "reason", "language", "brand"];
let openId = null;
let drawn = "";

const label = (names, key) => names[key] || key;
const detail = (text) => /^\d{4}-\d\d-\d\d \w+$/.test(text) ? slotName({ date: text.slice(0, 10), slot: text.slice(11) }) : label({ ...REASON, ...LANGUAGE }, text);
const slotName = (b) => `${new Date(b.date + "T00:00").toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" })}, ${b.slot}`;

function fill(select, all, names) {
  const chosen = select.value;
  select.replaceChildren(el("option", { value: "", text: all }), ...Object.entries(names).map(([value, text]) => el("option", { value, text })));
  select.value = chosen;
}

// -- loading ------------------------------------------------------------------

async function guarded(job) {
  try { await job(); } catch (error) {
    if (error.status === 401) signedOut(); else alert(error.message);
  }
}

function signedOut() {
  $("console").hidden = true;
  $("sign-in").hidden = false;
  $("password").focus();
}

async function refresh() {
  if ($("console").hidden) return;
  const query = new URLSearchParams({ source: $("source").value, search: $("search").value });
  FILTERS.forEach((f) => query.set(f, $(f).value));
  try {
    const [list, metrics, detail] = await Promise.all([
      api(`/api/ops/conversations?${query}`), api(`/api/ops/metrics?source=${$("source").value}`),
      openId ? api(`/api/ops/conversations/${openId}`) : null]);
    drawMetrics(metrics);
    drawList(list);
    if (detail && detail.id === openId) drawConversation(detail);
  } catch (error) {
    if (error.status === 401) signedOut(); else $("count").textContent = "Connection lost. Trying again...";
  }
}

async function start() {
  $("console").hidden = false;
  $("sign-in").hidden = true;
  await refresh();
}

// -- drawing --------------------------------------------------------------------

function duration(minutes) {
  if (minutes === null) return "–";
  if (minutes < 1) return "under 1 min";
  return minutes < 90 ? `${Math.round(minutes)} min` : `${(minutes / 60).toFixed(1)} h`;
}

function drawMetrics(m) {
  const metric = (value, text, title, lead) => el("div", { class: `metric ${lead ? "lead" : ""}`, title }, el("b", { text: value }), el("span", { text }));
  $("metrics").replaceChildren(
    metric(m.contacted, "contacted", "Customers sent a first message"),
    metric(m.replied, `replied (${m.replied_percent}%)`, "Customers who wrote back"),
    metric(m.resolved, `resolved (${m.resolved_percent}%)`, "Reached an outcome"),
    metric(`${m.rescued_percent}%`, `rescued (${m.rescued} booked again)`, "The TMS accepted a re-attempt and the parcel was not returned. The sandbox does not report deliveries, so the real figure will be lower.", true),
    metric(duration(m.median_minutes_to_resolve), "median time to resolve", "First message to outcome"),
    metric(m.returned, "returned", "Return confirmed"),
    metric(m.status.needs_desk, "need a person", "Waiting for the desk"),
  );
}

function drawList({ total, conversations, brands }) {
  fill($("brand"), "All brands", Object.fromEntries(brands.map((b) => [b, b])));
  $("count").textContent = total > conversations.length ? `Showing ${conversations.length} of ${total}` : `${total} conversation${total === 1 ? "" : "s"}`;
  const from = { customer: "Customer: ", desk: "Desk: ", agent: "" };
  $("list").replaceChildren(...conversations.map((c) =>
    el("button", { class: "row", "aria-current": String(c.id === openId), onclick: () => open(c.id) },
      el("div", { class: "line" }, el("strong", { text: `${c.name || "Customer"}, ${c.brand}` }), el("span", { class: `tag ${c.status}`, text: label(STATUS, c.status) })),
      el("div", { class: "last", text: c.last_message ? from[c.last_message.sender] + c.last_message.text : "No message sent" }),
      el("div", { class: "line small soft" }, el("span", { text: `${label(REASON, c.reason)}, ${label(LANGUAGE, c.language)}` }), el("span", { text: clock(c.updated_at) })))),
    conversations.length ? "" : el("p", { class: "empty", text: "No conversations match." }));
}

async function open(id) {
  openId = id;
  drawn = "";
  await refresh();
  if (innerWidth <= 720) $("talk").scrollIntoView(); // on a phone it is below the list
}

const act = (path, body = {}) => guarded(async () => { drawConversation(await api(`/api/ops/conversations/${openId}/${path}`, body)); refresh(); });

function drawConversation(c) {
  // The frame is rebuilt only when the owner changes, so typing is never interrupted.
  const frame = `${c.id} ${c.status}`;
  if (drawn !== frame) {
    drawn = frame;
    const ours = c.status === "human";
    $("talk").replaceChildren(
      el("header", {},
        el("div", {}, el("strong", { text: `${c.name || "Customer"}, ${c.brand}` }), " ", el("span", { class: `tag ${c.status}`, text: label(STATUS, c.status) }), el("br"), el("span", { class: "small soft", text: c.awb })),
        c.status !== "opted_out" && !ours && el("button", { class: "main", text: "Take over", onclick: () => act("take-over") }),
        ours && el("button", { text: "Hand back to agent", onclick: () => act("hand-back") }),
        ours && el("button", { text: "Mark resolved", onclick: () => act("resolve") }),
        el("a", { href: `/chat/${c.id}`, target: "_blank", rel: "noopener", class: "small", text: "Customer's view" })),
      el("div", { id: "messages", class: "messages", role: "log" }),
      ours ? el("form", { class: "composer", onsubmit: sendMessage },
        el("input", { id: "reply", autocomplete: "off", maxlength: "1000", placeholder: "Message the customer", "aria-label": "Message the customer" }), el("button", { class: "main", text: "Send" }))
        : el("p", { class: "notice", text: c.status === "opted_out" ? "This customer opted out. Nobody may message them." : "The agent is handling this. Take over to reply yourself." }));
  }
  drawMessages($("messages"), c.messages.map((m) =>
    el("div", { class: `bubble ${m.sender === "customer" ? "" : "right"} ${m.sender}` }, document.createTextNode(m.text),
      el("small", { text: `${{ customer: "Customer", agent: "Agent", desk: "Desk" }[m.sender]}, ${clock(m.at)}` }))),
    `${c.id} ${c.messages.length}`);
  drawSide(c);
}

function drawSide(c) {
  const version = JSON.stringify([c.id, c.status, c.booked, c.timeline.length, c.pending_writes]);
  if ($("side").dataset.version === version) return;
  $("side").dataset.version = version;
  const facts = { AWB: c.awb, Reason: label(REASON, c.reason), "Courier said": c.order.remark, Item: c.order.item, Cash: `₹${c.order.amount}`, City: c.order.city,
    Language: label(LANGUAGE, c.language), Booked: c.booked ? slotName(c.booked) : "Not booked" };
  const parts = [el("h2", { text: "Shipment" }), el("dl", {}, ...Object.entries(facts).flatMap(([k, v]) => [el("dt", { text: k }), el("dd", { text: v })]))];
  if (c.pending_writes.length) parts.push(el("p", { class: "notice", text: "Waiting for the TMS to confirm a change. It is retried automatically." }));
  if (c.status === "human" && !c.done.includes("rto")) {
    const choices = c.bookable.flatMap((d) => d.slots.map((slot) => el("option", { value: `${d.date} ${slot}`, text: slotName({ date: d.date, slot }) })));
    parts.push(el("h2", { text: "Act for the customer" }),
      el("form", { onsubmit: (e) => { e.preventDefault(); const [date, slot] = $("slot").value.split(" "); act("actions", { action: "reattempt", date, slot }); } },
        el("select", { id: "slot", "aria-label": "Day and time" }, ...choices), el("button", { class: "main", text: "Book re-attempt" }),
        el("button", { type: "button", class: "danger", text: "Confirm return", onclick: () => confirm("Send this order back? It will not be delivered.") && act("actions", { action: "rto" }) })));
  }
  parts.push(el("h2", { text: "Timeline" }), el("ol", {}, ...c.timeline.map((e) =>
    el("li", { class: e.event.endsWith("_OK") ? "good" : e.event.endsWith("REJECTED") ? "bad" : "" }, document.createTextNode(label(EVENT, e.event)),
      el("div", { class: "small soft", text: [clock(e.at), detail(e.detail)].filter(Boolean).join(", ") })))));
  $("side").replaceChildren(...parts);
}

async function sendMessage(event) {
  event.preventDefault();
  const text = $("reply").value.trim();
  if (!text) return;
  const send = (sure) => api(`/api/ops/conversations/${openId}/messages`, { text, sure });
  await guarded(async () => {
    let c;
    try { c = await send(false); } catch (error) {
      if (!error.confirm) throw error;
      if (!confirm(error.message)) return;
      c = await send(true);
    }
    $("reply").value = "";
    drawConversation(c);
  });
}

// -- controls ----------------------------------------------------------------------

$("sign-in").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/api/ops/sign-in", { password: $("password").value });
    $("password").value = $("sign-in-error").textContent = "";
    await start();
  } catch (error) { $("sign-in-error").textContent = error.message; }
});
$("sign-out").addEventListener("click", () => guarded(async () => { await api("/api/ops/sign-out", {}); signedOut(); }));
$("source").addEventListener("change", () => { openId = null; location.hash = ""; $("talk").replaceChildren(el("p", { class: "empty", text: "Choose a conversation from the list." })); $("side").replaceChildren(); $("side").dataset.version = ""; refresh(); });
FILTERS.forEach((f) => $(f).addEventListener("change", refresh));
$("search").addEventListener("input", refresh);
$("new-test").addEventListener("click", () => {
  $("test-link").hidden = true;
  $("test-create").hidden = false;
  $("test-error").textContent = "";
  $("test-dialog").showModal();
});
$("test-link").addEventListener("click", () => $("test-dialog").close());
$("test-cancel").addEventListener("click", () => $("test-dialog").close());
$("test-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("test-create").disabled = true;
  $("test-error").textContent = "Creating it in the TMS...";
  try {
    const { id } = await api("/api/ops/test-shipments", { reason: $("test-reason").value, language: $("test-language").value });
    $("test-link").href = `/chat/${id}`; // a plain link: browsers block tabs opened by script
    $("test-link").hidden = false;
    $("test-create").hidden = true;
    $("test-error").textContent = "";
    $("source").value = "test";
    open(id);
  } catch (error) { $("test-error").textContent = error.message; }
  $("test-create").disabled = false;
});

fill($("status"), "Any status", STATUS);
fill($("reason"), "Any reason", REASON);
fill($("language"), "Any language", LANGUAGE);
$("test-reason").replaceChildren(...Object.entries(REASON).map(([value, text]) => el("option", { value, text })));
api("/api/ops/metrics").then(start, signedOut);
repeat(4, refresh);
