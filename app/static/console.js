const STATUS = { needs_desk: "Needs a person", waiting: "In progress", human: "With the desk", resolved: "Resolved", closed: "Closed", opted_out: "Opted out" };
const REASON = { CUSTOMER_NOT_REACHABLE: "Not reachable", ADDRESS_ISSUE: "Address problem", FUTURE_DELIVERY_REQUESTED: "Asked for later", CUSTOMER_REFUSED: "Refused", COD_NOT_READY: "Cash not ready" };
const LANGUAGE = { en: "English", hinglish: "Hinglish", hi: "Hindi", ta: "Tamil" };
const EVENT = {
  NDR_RECEIVED: "Delivery failed", CUSTOMER_CONTACTED: "Customer contacted", REMINDER_SENT: "Reminder sent", AI_READ: "Unclear message, read by AI",
  APP_READ: "Unclear message, read by our own reader", BRAND_ANSWERED: "Answered with a business rule",
  TMS_REATTEMPT_OK: "Re-attempt booked", TMS_ADDRESS_OK: "Address updated", TMS_PREPAID_OK: "Switched to online payment",
  TMS_RTO_OK: "Return confirmed", TMS_OPT_OUT_OK: "Opt-out recorded in the TMS", TMS_REATTEMPT_REJECTED: "TMS refused the re-attempt",
  TMS_ADDRESS_REJECTED: "TMS refused the address", TMS_PREPAID_REJECTED: "TMS refused the payment change", TMS_RTO_REJECTED: "TMS refused the return",
  DESK_ASKED_FOR_ADDRESS: "Desk changed the address", DESK_ASKED_FOR_ONLINE_PAYMENT: "Desk asked for online payment", WHATSAPP_FAILED: "WhatsApp message not delivered",
  DESK_WROTE: "Desk wrote to the customer", DESK_ASKED_FOR_REATTEMPT: "Desk asked for a re-attempt", DESK_ASKED_FOR_RETURN: "Desk asked for a return",
  DESK_TOOK_OVER: "Desk took over", DESK_HANDED_BACK: "Handed back to the agent", DESK_RESOLVED: "Marked resolved by the desk",
  CONVERSATION_NEEDS_DESK: "Passed to the desk", CONVERSATION_RESOLVED: "Resolved", CONVERSATION_CLOSED: "Closed politely",
  CONVERSATION_WAITING: "Conversation reopened", CONVERSATION_OPTED_OUT: "Customer opted out",
  PARCEL_OUT_FOR_DELIVERY: "Out for delivery", PARCEL_DELIVERED: "Delivered", PARCEL_FAILED_AGAIN: "Delivery failed again", PARCEL_RETURNED: "Went back to the brand",
  DELIVERY_FAILED_AGAIN: "Delivery failed again", DESK_ASSIGNED: "Case given", SUSPICIOUS_MESSAGE: "Suspicious message",
  BOOKING_MOVED: "Moved by somebody else in the TMS", BOOKING_CANCELLED: "Cancelled by somebody else in the TMS", BOOKING_RETURNED: "Returned by somebody else in the TMS",
  PARCEL_STATUS_UNKNOWN: "The TMS reports a status we do not know", PRIORITY_RAISED: "Marked urgent", PRIORITY_LOWERED: "No longer urgent",
  TMS_REATTEMPT_GIVEN_UP: "Booking not confirmed, given up", TMS_ADDRESS_GIVEN_UP: "Address change not confirmed, given up", TMS_PREPAID_GIVEN_UP: "Payment change not confirmed, given up",
  TMS_RTO_GIVEN_UP: "Return not confirmed, given up", TMS_OPT_OUT_GIVEN_UP: "Opt-out not confirmed in the TMS, given up",
};
const OUTCOME = { booked: "Booked", out_for_delivery: "Out for delivery", delivered: "Delivered", failed_again: "Failed again", returned: "Went back" };
const SAID = { our_write: "confirmed by the TMS", polling: "the TMS said so when we asked", webhook: "the TMS said so after its webhook" };
const RESOLUTION = { booked: "Booked again", returned: "Sent back", informed: "Question answered", brand_takes_over: "The brand takes over", not_reached: "Could not be reached", duplicate: "Same case twice", other: "Another way" };
const WRITE = { reattempt: "Book a re-attempt", address: "Change the address", prepaid: "Switch to online payment", rto: "Return the order", opt_out: "Record the opt-out" };
const WHY = {
  no_reply: "Never replied", went_quiet: "Went quiet halfway", wants_person: "Asked for a person", not_understood: "Not understood three times", claim: "Says it is paid, or not them",
  question: "A business rule passes it on", brand_setting: "The brand wants a person", after_booking: "Wrote again after booking", tms_refused: "The TMS refused it",
  tms_down: "The TMS did not answer", changed_elsewhere: "Somebody changed the booking in the TMS", messages: "Wants fewer messages", undelivered: "WhatsApp could not reach them", unanswered: "Their message could not be worked on", other: "Another reason",
};
const AUDIT = {
  SIGNED_IN: "Signed in", SIGN_IN_FAILED: "Wrong name or password", BRAND_ADDED: "Added a brand", BRAND_REMOVED: "Removed a brand", BRAND_CHANGED: "Changed a brand",
  DESK_TOOK_OVER: "Took over", DESK_HANDED_BACK: "Handed back", DESK_RESOLVED: "Marked resolved", DESK_ASSIGNED: "Gave the case", MESSAGE_SENT: "Wrote to the customer",
  ADDRESS_ASKED: "Changed an address", ONLINE_PAYMENT_ASKED: "Asked for online payment", ALERT: "Alert sent", ALERT_OVER: "Alert over",
  REATTEMPT_ASKED: "Asked for a re-attempt", RETURN_ASKED: "Asked for a return", PERSONAL_DATA_DELETED: "Deleted personal data", CHAT_LINK_MADE: "Made a chat link", CHAT_LINKS_REVOKED: "Ended chat links", KEYS_ROTATED: "Locked the TMS keys anew",
  NOTE_ADDED: "Wrote a note", PRIORITY_CHANGED: "Changed the urgency", TRIED_AGAIN: "Tried again", SET_ASIDE: "Set aside",
};
const FILTERS = ["reason", "language", "brand"];
const PAGES = { dashboard: "Dashboard", conversations: "Conversations", brands: "Brands", system: "System" };
const TONE = { friendly: "Friendly", formal: "Formal" };
const MAY = {
  prepaid: { name: "Offer online payment", off: "Off: it is not offered.", on: "Offered", no: "Not offered" },
  address: { name: "Change the address", off: "Off: it collects the address, and a person changes it.", on: "Agent", no: "A person" },
  rto: { name: "Return the order", off: "Off: a person decides.", on: "Agent", no: "A person" },
};
const DOES = {
  CUSTOMER_NOT_REACHABLE: "Asks which day and time suits them", ADDRESS_ISSUE: "Asks for the house number, a landmark and the pincode, then a day",
  FUTURE_DELIVERY_REQUESTED: "Books the day they choose", CUSTOMER_REFUSED: "Asks if they still want it, and returns it if not",
  COD_NOT_READY: "Offers online payment, or another day",
};
const SENT = { new: "waiting to be sent", sending: "being sent", unknown: "not sure it was sent", sent: "sent", delivered: "arrived", read: "read", failed: "not delivered" };
const PAGE = 100;
const view = { limit: PAGE, page: "", split: "reason", source: "pilot", status: "", only: "", id: undefined, frame: "" };
let me = { role: "viewer", people: [], may_delete: false };
const RANK = { viewer: 0, agent: 1, admin: 2 };
const may = (role) => RANK[me.role] >= RANK[role];

// What this tab showed last, so that a reload shows it at once while the new answer is on its way.
// It stays in this tab, and goes when the tab is closed or somebody signs out.
const kept = {
  get: (name) => { try { return JSON.parse(sessionStorage.getItem(name)); } catch { return null; } },
  set: (name, value) => { try { sessionStorage.setItem(name, JSON.stringify(value)); } catch { /* storage can be blocked or full */ } },
  clear: () => { try { ["me", "source", "dashboard", "brands"].forEach((name) => sessionStorage.removeItem(name)); } catch { /* the same */ } },
};

const label = (names, key) => names[key] || key;
const slotText = (date, slot) => `${new Date(date + "T00:00").toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" })}, ${slot}`;
const mood = (event) => event.endsWith("_OK") || event.endsWith("RESOLVED") ? "good" : event.endsWith("REJECTED") || event.endsWith("GIVEN_UP") || event === "CONVERSATION_NEEDS_DESK" ? "bad" : "";
const detail = (text) => /^\d{4}-\d\d-\d\d \w+$/.test(text) ? slotText(...text.split(" ")) : label({ ...REASON, ...LANGUAGE }, text);

// Redraw a part of the page only when its data changed, and give the keyboard focus back.
function draw(node, data, build) {
  const version = JSON.stringify(data);
  if (node.dataset.version === version) return;
  node.dataset.version = version;
  const focused = node.contains(document.activeElement) && document.activeElement.dataset.key;
  node.classList.toggle("fresh", node.dataset.source !== view.source); // bars grow when you open a view, not at every reload
  node.dataset.source = view.source;
  node.replaceChildren(...build().filter(Boolean));
  if (focused) node.querySelector(`[data-key="${CSS.escape(focused)}"]`)?.focus();
}

// kind: "" for done, "bad" for a failure (stays longer), "working" (stays until the outcome replaces it)
function toast(text, kind = "") {
  $("toast").textContent = text;
  $("toast").className = `toast ${kind}`;
  $("toast").hidden = !text;
  clearTimeout(toast.timer);
  if (kind !== "working") toast.timer = setTimeout(() => { $("toast").hidden = true; }, kind ? 12e3 : 5e3);
}

function ask(title, text, yes, danger) {
  $("ask-title").textContent = title;
  $("ask-text").textContent = text;
  $("ask-yes").textContent = yes;
  $("ask-yes").classList.toggle("danger", Boolean(danger));
  $("ask").returnValue = "";
  $("ask").showModal();
  return new Promise((done) => $("ask").addEventListener("close", () => done($("ask").returnValue === "yes"), { once: true }));
}

function failed(error) {
  if (error.status === 401) signedOut();
  else toast(error.offline ? "The connection broke before an answer came. Check here whether it was done before you try again." : error.message, "bad");
}

// -- signing in -------------------------------------------------------------------

// Only a clear "not signed in" shows the sign-in page. A server that does not answer is something else.
async function start() {
  const before = kept.get("me");
  if (before) signedIn(before);
  try {
    const now = await api("/api/ops/me");
    if (!before) signedIn(now); else know(now);
  } catch (error) {
    if (before && error.status !== 401) return setTimeout(start, 4000); // refresh() tells that the connection is gone
    if (error.status === 401) return signedOut();
    $("splash").textContent = `${error.offline ? "No connection." : "The server does not answer."} Trying again...`;
    setTimeout(start, 4000);
  }
}

async function signedOut() {
  kept.clear();
  forgetPage();
  $("splash").hidden = $("console").hidden = true;
  $("gate").hidden = false;
  $("password").focus();
  const { demo_password: demo, names } = await api("/api/ops/sign-in").catch(() => ({}));
  $("name").hidden = $("name-label").hidden = !names;
  $("hint").hidden = !demo;
  if (demo) $("hint").replaceChildren("Reviewing the project? The demo password is ", el("strong", { text: demo }), names ? " (leave the name empty)." : "");
}

function know(who) {
  me = who;
  kept.set("me", who);
  document.querySelector('[data-source="demo"]').hidden = !me.sample;
  $("new-test").hidden = !may("agent") || me.can_try === false;
  $("add-brand").hidden = !may("admin");
}

// Nothing of the last person stays on the page for the next one.
function forgetPage() {
  me = { role: "viewer", people: [], may_delete: false };
  Object.assign(view, { source: "pilot", status: "", only: "", chosen: false });
  document.querySelectorAll("[data-version]").forEach((node) => { node.replaceChildren(); delete node.dataset.version; });
  running.clear();
  drafts.clear();
}

function signedIn(who) {
  know(who);
  const last = kept.get("source");
  if (!view.chosen) choose("source", last && (last !== "demo" || me.sample) ? last : me.start);
  $("splash").hidden = $("gate").hidden = true;
  $("console").hidden = false;
  route();
}

// -- loading -----------------------------------------------------------------------

// Reads what the open page needs, and returns the function that shows it.
async function load() {
  const metrics = () => api(`/api/ops/metrics?source=${view.source}`);
  if (view.page === "dashboard") {
    const { source } = view;
    const dashboard = await api(`/api/ops/dashboard?source=${source}`);
    return () => { kept.set("dashboard", { source, dashboard }); drawDashboard(dashboard); };
  }
  if (view.page === "brands") {
    const brands = await api("/api/ops/brands");
    return () => { kept.set("brands", brands); drawBrands(brands); };
  }
  if (view.page === "system") {
    const [system, audit, givenUp] = await Promise.all([api("/api/ops/system"), may("admin") && api("/api/ops/audit"), api("/api/ops/given-up")]);
    return () => { drawSystem(system, audit); drawGivenUp(givenUp); };
  }
  const query = new URLSearchParams({ source: view.source, status: view.status, search: $("search").value, only: view.only, limit: view.limit });
  FILTERS.forEach((f) => query.set(f, $(f).value));
  const [list, m, talk] = await Promise.all([api(`/api/ops/conversations?${query}`), metrics(),
    view.id && api(`/api/ops/conversations/${view.id}`).catch((error) => { if (error.status !== 404) throw error; return "gone"; })]);
  return () => {
    drawWaiting(m);
    drawTabs(m);
    drawList(list);
    if (talk === "gone") { location.hash = "conversations"; toast("That conversation no longer exists.", "bad"); } else if (talk) drawTalk(talk);
  };
}

// The timer waits for an answer that is still on its way. A click does not: it asks again,
// and the older answer is dropped when it comes, so the list always matches the filters.
async function refresh(byTimer = false) {
  if ($("console").hidden || (byTimer && refresh.running)) return;
  const turn = refresh.turn = (refresh.turn || 0) + 1;
  refresh.running = true;
  let lost = null;
  try {
    const show = await load();
    if (turn !== refresh.turn) return;
    show();
  } catch (error) {
    if (turn !== refresh.turn) return;
    lost = error;
  }
  refresh.running = false;
  $("console").classList.remove("loading");
  if (lost?.status === 401) return signedOut();
  online(lost);
}

// The last picture of this page, until the new one is here.
function showKept() {
  const dashboard = view.page === "dashboard" && kept.get("dashboard");
  if (dashboard && dashboard.source === view.source) drawDashboard(dashboard.dashboard);
  const brands = view.page === "brands" && kept.get("brands");
  if (brands) drawBrands(brands);
}

function reload() { // what is on screen no longer matches the choice, so it fades until the answer is here
  view.limit = PAGE;
  $("console").classList.add("loading");
  return refresh();
}

function online(error) {
  if (error) {
    const since = online.last ? ` What you see is from ${clock(online.last)}.` : "";
    $("lost").textContent = `${error.offline ? "No connection." : "The server does not answer."}${since} Trying again...`;
  } else {
    if (!$("lost").hidden) toast("Back online.");
    online.last = Date.now();
  }
  $("lost").hidden = !error;
  $("live").textContent = error ? "Not updating" : "Live";
  $("live").classList.toggle("off", Boolean(error));
}

// The page and the open conversation are part of the address, so reload and Back work.
function route() {
  const place = location.hash.slice(1) || "dashboard";
  const id = place in PAGES ? null : place;
  const page = id ? "conversations" : place;
  if (page !== view.page) $("console").classList.add("loading");
  view.page = page;
  $("sources").hidden = view.page === "brands" || view.page === "system"; // the same for all of them
  for (const page of Object.keys(PAGES)) {
    $(page).hidden = view.page !== page;
    if (view.page === page) $(`to-${page}`).setAttribute("aria-current", "page"); else $(`to-${page}`).removeAttribute("aria-current");
  }
  document.title = `${PAGES[view.page]} | NDR desk`;
  if (id !== view.id) {
    view.id = id;
    view.frame = "";
    $("side").dataset.version = "";
    $("side").replaceChildren();
    $("talk").replaceChildren(id ? el("div", { class: "nothing" }, el("p", { class: "wait", text: "Opening the conversation..." })) : el("div", { class: "nothing" }, el("strong", { text: "No conversation open" }), el("span", { text: "Pick one from the list to read it or take over." })));
  }
  $("console").classList.toggle("show-talk", Boolean(id));
  $("console").classList.remove("show-side");
  document.querySelectorAll(".row").forEach((row) => row.setAttribute("aria-current", String(row.dataset.key === id)));
  try { showKept(); } catch { kept.clear(); } // kept by an older version of this page
  refresh();
}

// -- results, tabs and list ------------------------------------------------------------

function duration(minutes) {
  if (minutes === null) return "–";
  if (minutes < 1) return "<1 min";
  return minutes < 90 ? `${Math.round(minutes)} min` : `${(minutes / 60).toFixed(1)} h`;
}

const money = (rs) => `₹${rs.toLocaleString("en-IN", rs < 10 ? { minimumFractionDigits: 2, maximumFractionDigits: 2 } : { maximumFractionDigits: 0 })}`;

function bar(percent) {
  const fill = el("i");
  fill.style.width = `${percent}%`; // set here because the page forbids inline styles
  return el("div", { class: "track", "aria-hidden": "true" }, fill);
}
const share = (part, whole) => whole ? Math.round((100 * part) / whole) : 0;

function drawWaiting(m) {
  $("waiting").textContent = m.status.needs_desk;
  $("waiting").hidden = !m.status.needs_desk;
}

function drawDashboard({ metrics: m, groups, activity }) {
  drawWaiting(m);
  $("made-up").hidden = view.source !== "demo";
  $("dashboard-about").textContent = { demo: "Two weeks at a made-up desk. The answers are the agent's own; the customers and what became of the parcels are invented.",
    test: "Conversations started from “Try as a customer” and by automated tests.",
    pilot: `Every customer the agent contacted after a failed delivery.${m.contacted && !m.replied ? " The TMS sandbox has no real people in it, so nobody can answer here." : ""}` }[view.source];
  const { per_rescue: perBooking, per_rescue_with_desk: withDesk } = m.cost;
  const late = m.desk.late_now;
  const card = (name, value, note, more = {}) => el(more.onclick ? "button" : "div", { class: `card figure ${more.kind || ""}`, title: more.title, onclick: more.onclick, "data-key": more.onclick && name },
    el("span", { class: "name", text: name }), el("span", { class: "value", text: value }), el("span", { class: "soft small", text: note }));
  const costs = `${m.messages_sent} messages at WhatsApp prices (this web chat is free), ${m.ai_readings} unclear messages read by AI, and ${m.handed_to_desk} cases for the desk, using estimated staff costs. Hosting is not included.`;
  draw($("cards"), m, () => [
    card("Delivered", m.delivered, m.delivered ? `${Math.round(m.delivered_percent)}% of the customers contacted` : "The TMS has not reported one yet", { title: "The TMS says the parcel arrived. Only this is a real rescue: a booking can still fail." }),
    card("Booked again", m.rescued, `${Math.round(m.rescued_percent)}% of the customers contacted`, { title: "The TMS accepted a new day. Not all of these parcels will arrive." }),
    card("Needs a person", m.status.needs_desk, late ? `${late} waiting over ${m.desk.sla_minutes} min` : m.status.needs_desk ? "All in time" : "Nobody is waiting", { kind: m.status.needs_desk ? "urgent" : "", onclick: () => { view.status = "needs_desk"; location.hash = "conversations"; } }),
    m.cost_per_delivered !== null ? card("Cost per delivery", money(m.cost_per_delivered), `${money(m.cost.running / m.delivered)} without desk time`, { title: costs }) :
    card("Cost per booking", perBooking === null ? "–" : money(perBooking), perBooking === null ? "Nothing booked yet" : `${money(withDesk)} with desk time`, { title: costs }),
  ]);

  const steps = (list, whole) => list.map(([name, count, title]) => el("div", { class: "step", title: title || `${name}: ${count} of ${whole} customers, ${share(count, whole)}%` },
    el("span", { text: name }), bar(share(count, whole)), el("b", { text: count })));
  const note = (text) => el("p", { class: "soft small", text });
  draw($("funnel"), m, () => [...steps([["Contacted", m.contacted], ["Replied", m.replied], ["Booked", m.rescued], ["Delivered", m.delivered]], m.contacted),
    m.speed.counted && note(`${Math.round(m.speed.in_time_percent)}% heard from us within ${m.speed.within} minutes of the failed attempt, typically after ${duration(m.speed.median_minutes)}.`),
    note([`${m.resolved} of ${m.contacted} are settled.`, m.returned ? `${m.returned} sent back, as the customer asked.` : "No order was sent back.", m.median_minutes_to_resolve !== null && `Typical time from first message to outcome: ${duration(m.median_minutes_to_resolve)}.`].filter(Boolean).join(" "))]);
  const { returned: _, ...still } = m.outcomes; // it also counts the parcels that customers did not want: those were never booked again
  const bookings = m.rescued;
  const booked = [...Object.entries(still), ["returned", bookings - Object.values(still).reduce((sum, count) => sum + count, 0)]];
  draw($("outcomes"), m.outcomes, () => bookings ? [...steps(booked.map(([name, count]) => [OUTCOME[name], count, `${count} of ${bookings} bookings`]), bookings),
    note("As the TMS last told us. We ask from the booked day on.")] : [el("p", { class: "soft", text: "Nothing is booked yet." })]);
  draw($("reasons"), m.desk, () => m.desk.cases ? [...steps(Object.entries(m.desk.reasons).slice(0, 5).map(([name, count]) => [label(WHY, name), count, `${count} of ${m.desk.cases} cases`]), m.desk.cases),
    note(`${Math.round(m.desk.on_time_percent)}% reached a person within ${m.desk.sla_minutes} minutes${m.desk.median_wait_minutes === null ? "" : `, typically after ${duration(m.desk.median_wait_minutes)}`}.`),
    Object.keys(m.desk.resolutions).length && note(`How people ended them: ${Object.entries(m.desk.resolutions).map(([name, count]) => `${label(RESOLUTION, name).toLowerCase()} ${count}`).join(", ")}.`)] : [el("p", { class: "soft", text: "No case has come to the desk yet." })]);

  draw($("activity"), [activity, Math.floor(Date.now() / 6e4)], () => activity.length ? activity.map((a) => el("button", { class: "event", "data-key": `event-${a.id}`, onclick: () => { location.hash = a.conversation_id; } },
    el("span", { class: `dot ${mood(a.event)}` }),
    el("span", {}, el("strong", { text: label(EVENT, a.event) }), el("span", { class: "soft small", text: [`${a.name || "Customer"}, ${a.brand}`, detail(a.detail)].filter(Boolean).join(", ") })),
    el("time", { class: "soft small", datetime: a.at, text: ago(a.at) }))) : [el("p", { class: "soft", text: "Nothing has happened yet." })]);

  drawFigures(m);
  drawMatrix(groups);
}

// Every figure with how we know it, so that nobody takes an estimate or a booking for a delivery.
function drawFigures(m) {
  const of = (count, percent) => `${count} (${percent}%)`;
  const dollars = (usd) => usd === null ? "–" : usd ? `$${usd.toPrecision(2)}` : "$0";
  const writes = m.tms_writes;
  draw($("figures"), m, () => [el("table", {}, el("thead", {}, el("tr", {}, ...["Figure", "Value", "How we know"].map((text, n) => el("th", { scope: "col", class: n === 1 ? "number" : "", text })))),
    el("tbody", {}, ...[
      ["Failed deliveries received", m.received, "Counted"],
      ["Customers contacted", m.contacted, "Counted"],
      ["Replied", of(m.replied, m.replied_percent), "Counted"],
      ["Settled by the agent alone", of(m.agent_resolved, m.agent_resolved_percent), "Counted"],
      ["Handed to a person", of(m.handed_to_desk, m.handed_to_desk_percent), "Counted"],
      ["Re-attempts booked", of(m.rescued, m.rescued_percent), "Confirmed by the TMS. A booking is not a delivery"],
      ["Deliveries", of(m.delivered, m.delivered_percent), "Reported by the TMS"],
      ["Sent back", of(m.returned, m.returned_percent), "Confirmed by the TMS"],
      ["Average time to an outcome", duration(m.average_minutes_to_resolve), "Counted"],
      ["Changes the TMS refused, or that expired or were given up", writes.rejected + writes.expired + writes.dead, "Counted"],
      ["WhatsApp messages not delivered", m.whatsapp.messages ? `${m.whatsapp.failed} of ${m.whatsapp.messages}` : "Not used", m.whatsapp.messages ? "Reported by WhatsApp" : ""],
      ["AI cost per customer", dollars(m.ai_cost_usd.per_conversation), "Charged by the AI's provider, for answered calls"],
      ["Cost per booking, with desk time", m.cost.per_rescue_with_desk === null ? "–" : money(m.cost.per_rescue_with_desk), "Estimated from the prices in the settings"],
      ["Cost per delivery, with desk time", m.cost_per_delivered === null ? "–" : money(m.cost_per_delivered), "Estimated costs, over reported deliveries"],
    ].map(([name, value, how]) => el("tr", {}, el("th", { scope: "row", text: name }), el("td", { class: "number", text: value }), el("td", { class: "soft", text: how })))))]);
}

function drawMatrix(groups) {
  drawMatrix.groups = groups;
  const by = view.split;
  const names = { reason: REASON, language: LANGUAGE, brand: {} }[by];
  const part = (row, key) => el("td", {}, el("div", { class: "part", title: `${row[key]} of ${row.customers} customers` }, bar(share(row[key], row.customers)), el("span", { text: `${share(row[key], row.customers)}%` })));
  draw($("matrix"), [by, groups[by]], () => groups[by].length ? [el("table", {},
    el("thead", {}, el("tr", {}, ...[{ reason: "Why it failed", language: "Language", brand: "Brand" }[by], "Customers", "Replied", "Booked", "Delivered", "Sent back", by === "reason" && "What the agent does"]
      .filter(Boolean).map((text, n) => el("th", { scope: "col", class: n === 1 || n === 5 ? "number" : "", text })))),
    el("tbody", {}, ...groups[by].map((row) => el("tr", {}, el("th", { scope: "row", text: label(names, row.name) }), el("td", { class: "number", text: row.customers }), part(row, "replied"), part(row, "rescued"), part(row, "delivered"),
      el("td", { class: "number", text: row.returned }), by === "reason" && el("td", { class: "soft", text: DOES[row.name] || "" })))))]
    : [el("p", { class: "soft", text: "No customers yet." })]);
}

// -- settings per brand ------------------------------------------------------------------

function drawBrands({ brands: all, examples, ai_model: aiModel }) {
  Object.assign(drawBrands, { aiModel, examples, all });
  const brands = all.filter((b) => b.active);
  const removed = all.filter((b) => !b.active);
  $("removed").hidden = !removed.length;
  draw($("removed-list"), [removed, me.role], () => removed.map((b) => el("span", { class: "chip" }, el("strong", { text: b.name }), el("span", { class: "soft small", text: customers(b.customers) }),
    may("admin") && el("button", { class: "link", text: "Add back", "data-key": `back-${b.name}`, onclick: (event) => bringBack(b, event.currentTarget) }))));
  draw($("brand-table"), [brands, me.role], () => brands.length ? [el("table", {},
    el("thead", {}, el("tr", {}, ...["Brand", "Tone", "Answers in", "Online payment", "Address changes", "Returns", "Business rules", ""].map((text) => el("th", { scope: "col", text })))),
    el("tbody", {}, ...brands.map((b) => el("tr", {}, el("th", { scope: "row", text: b.name }), el("td", { text: TONE[b.tone] }),
      el("td", { text: b.languages.length === Object.keys(LANGUAGE).length ? "All four languages" : b.languages.map((l) => LANGUAGE[l]).join(", ") }),
      ...Object.entries(MAY).map(([action, may]) => el("td", {}, b.actions.includes(action) ? may.on : el("span", { class: "slip", text: may.no }))),
      el("td", { text: b.answers.length || "None", class: b.answers.length ? "" : "soft" }),
      el("td", { class: "number" }, el("div", { class: "row-buttons" },
        el("button", { text: may("admin") ? "Edit" : "View", "data-key": `edit-${b.name}`, "aria-label": `${may("admin") ? "Edit" : "View"} ${b.name}`, title: b.changed_at && `Changed ${dayLabel(b.changed_at)}${b.changed_by && ` by ${b.changed_by}`}`, onclick: () => editBrand(b, examples) }),
        may("admin") && el("button", { text: "Remove", "data-key": `remove-${b.name}`, "aria-label": `Remove ${b.name}`, onclick: () => removeBrand(b) })))))))]
    : [el("p", { class: "soft", text: "No brands yet. Add one, or wait for the first failed delivery: its brand appears here by itself." })]);
}

const customers = (count) => `${count} ${count === 1 ? "customer" : "customers"}`;

async function removeBrand(brand) {
  const what = brand.customers ? `Customers of ${brand.name} will not be contacted after a failed delivery any more. Open conversations are still finished. Its settings are kept, and you can add it back.`
    : `${brand.name} has had no customers yet, so its settings are deleted for good.`;
  if (!await ask(`Remove ${brand.name}?`, what, "Remove", true)) return;
  try {
    drawBrands(await api("/api/ops/brands/remove", { name: brand.name }));
    $("brand-dialog").close();
    toast(`${brand.name} is removed.`);
  } catch (error) { failed(error); }
}

async function bringBack(brand, button) {
  const ready = busy(button, "Adding...");
  try {
    drawBrands(await api("/api/ops/brands/add", { name: brand.name }));
    toast(`${brand.name} is back, with its old settings.`);
  } catch (error) { failed(error); ready(); }
}

$("add-brand").addEventListener("click", () => { $("add-form").reset(); $("add-error").textContent = ""; $("add-dialog").showModal(); });
$("add-cancel").addEventListener("click", () => $("add-dialog").close());
$("add-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("add-error").textContent = "";
  const ready = busy($("add-save"), "Adding...");
  try {
    const answer = await api("/api/ops/brands/add", { name: $("add-name").value });
    drawBrands(answer);
    $("add-dialog").close();
    editBrand(answer.brands.find((b) => b.name === answer.added), answer.examples);
  } catch (error) {
    if (error.status === 401) { $("add-dialog").close(); signedOut(); } else $("add-error").textContent = error.message;
  }
  ready();
});

function option(type, name, value, checked, title, note) {
  return el("label", { class: "option" }, el("input", { type, name, value, checked: checked ? "" : null }), el("span", {}, el("strong", { text: title }), note && el("span", { class: "soft small", text: note })));
}

// One business rule: how customers ask it, what the agent answers, and if a person takes over then.
function ruleCard(rule = { asks: [], says: {}, person: false }) {
  const area = (part, text, value, more = {}) => el("label", {}, el("span", { text }), el("textarea", { rows: 2, "data-part": part, ...more, text: value }));
  const others = Object.entries(LANGUAGE).filter(([key]) => key !== "en");
  const card = el("div", { class: "rule" },
    area("asks", "Words to look for, one on each line", rule.asks.join("\n"), { placeholder: "exchange\nsize change\nsize chhota" }),
    area("en", "The agent answers", rule.says.en || "", { maxlength: 400, placeholder: "Yes, within 7 days. The courier brings the new size." }),
    el("details", { open: others.some(([key]) => rule.says[key]) ? "" : null }, el("summary", { text: "The answer in other languages" }),
      el("p", { class: "soft small", text: "Without these, customers get the English answer." }), ...others.map(([key, name]) => area(key, name, rule.says[key] || "", { maxlength: 400 }))),
    el("div", { class: "rule-foot" }, option("checkbox", "", "", rule.person, "Then pass it to a person"),
      el("button", { type: "button", class: "link", text: "Remove", onclick: () => { card.remove(); $("brand-add").focus(); } })));
  return card;
}

function chosenRules() {
  return [...$("brand-rules").children].map((card) => {
    const text = (part) => card.querySelector(`[data-part="${part}"]`).value.trim();
    return { asks: text("asks").split("\n").filter((line) => line.trim()), person: card.querySelector("input").checked,
      says: Object.fromEntries(Object.keys(LANGUAGE).map((key) => [key, text(key)]).filter(([, answer]) => answer)) };
  });
}

function addRule(rule) {
  const card = ruleCard(rule);
  $("brand-rules").append(card);
  card.querySelector(rule ? '[data-part="en"]' : "textarea").focus();
}

const SAID_BY = {
  rule: (because) => `From your business rule “${because}”`, reader: (because) => `Our own reader took it as: ${because}`,
  agent: () => "The agent knows this without your rules", unknown: () => "The agent does not know this yet",
};

function showSaid({ says, by, because }, text) {
  $("brand-said").append(el("p", { class: "bubble right", text }), el("p", { class: "bubble", text: says }), el("p", { class: "soft small why", text: SAID_BY[by](because) }),
    ...(by === "unknown" && may("admin") ? [el("button", { type: "button", text: "Add a rule for it", onclick: () => addRule({ asks: [text], says: {}, person: false }) })] : []));
  $("brand-said").scrollTop = $("brand-said").scrollHeight;
}

function editBrand(brand, examples) {
  const show = (b) => {
    $("brand-tones").replaceChildren(...Object.entries(TONE).map(([tone, name]) => option("radio", "tone", tone, b.tone === tone, name, examples[tone].replace("{brand}", brand.name))));
    $("brand-languages").replaceChildren(...Object.entries(LANGUAGE).map(([key, name]) => option("checkbox", "language", key, b.languages.includes(key), name)));
    $("brand-actions").replaceChildren(...Object.entries(MAY).map(([key, may]) => option("checkbox", "action", key, b.actions.includes(key), may.name, may.off)));
  };
  const choice = () => {
    const chosen = new FormData($("brand-form"));
    return { name: brand.name, tone: chosen.get("tone"), languages: chosen.getAll("language"), actions: chosen.getAll("action"), answers: chosenRules(), notes: $("brand-notes").value };
  };
  const failed = (error) => {
    if (error.status === 401) { $("brand-dialog").close(); signedOut(); return; }
    $("brand-error").textContent = error.message;
  };
  const attempt = async (text) => {  // asks the server, so what you see is what the agent does
    $("brand-error").textContent = "";
    try {
      const result = await api("/api/ops/brands/try", { ...choice(), text });
      $("brand-prompt").querySelector("pre").textContent = result.prompt;
      if (text) showSaid(result, text);
    } catch (error) { failed(error); }
  };
  show(brand);
  $("brand-rules").replaceChildren(...brand.answers.map((rule) => ruleCard(rule)));
  $("brand-notes").value = brand.notes;
  $("brand-notes-about").textContent = drawBrands.aiModel ? "They become part of its system prompt, with your rules. They explain your business, and cannot change what the agent is allowed to do."
    : "They become part of its system prompt. No AI model is connected at the moment, so the notes have no effect yet. Your business rules work without one.";
  $("brand-text").value = "";
  $("brand-said").replaceChildren(el("p", { class: "soft small", text: "Each message is answered by the agent with these settings, as if it were the customer's first. Nothing is saved or sent." }));
  $("brand-prompt").open = false;
  $("brand-prompt").ontoggle = () => { if ($("brand-prompt").open) attempt(""); };
  $("brand-add").onclick = () => addRule();
  $("brand-try").onclick = async () => {
    const text = $("brand-text").value.trim();
    if (!text) { $("brand-text").focus(); return; }
    const ready = busy($("brand-try"), "Trying...");
    await attempt(text);
    $("brand-text").value = "";
    ready();
  };
  $("brand-text").onkeydown = (event) => { if (event.key === "Enter" && !event.isComposing) { event.preventDefault(); $("brand-try").click(); } };
  $("brand-title").textContent = brand.name;
  $("brand-error").textContent = "";
  $("brand-standard").onclick = () => show({ tone: "friendly", languages: Object.keys(LANGUAGE), actions: Object.keys(MAY) });
  $("brand-form").onsubmit = async (event) => {
    event.preventDefault();
    if (!new FormData($("brand-form")).has("language")) { $("brand-error").textContent = "Choose at least one language."; return; }
    $("brand-error").textContent = "";
    const ready = busy($("brand-save"), "Saving...");
    try {
      drawBrands(await api("/api/ops/brands", choice()));
      $("brand-dialog").close();
      toast(`Saved for ${brand.name}.`);
    } catch (error) { failed(error); }
    ready();
  };
  const start = JSON.stringify(choice());
  $("brand-dialog").unsaved = () => may("admin") && JSON.stringify(choice()) !== start;
  $("brand-remove").onclick = () => removeBrand(brand);
  document.querySelectorAll("#brand-dialog .editor-parts :is(input, textarea, button), #brand-save").forEach((control) => { control.disabled = !may("admin"); });
  $("brand-save").hidden = $("brand-remove").hidden = !may("admin");
  $("brand-dialog").showModal();
  $("brand-dialog").querySelector(".editor-parts").scrollTop = 0;
}

async function closeBrand() {
  if (!$("brand-dialog").unsaved() || await ask("Close without saving?", "Your changes to this brand are not saved yet.", "Close without saving", true)) $("brand-dialog").close();
}

// -- system ---------------------------------------------------------------------------------

function drawSystem(system, audit) {
  const { tms, ai, webhooks, writes, alerts, whatsapp } = system;
  $("alerts").textContent = alerts.length;
  $("alerts").hidden = !alerts.length;
  draw($("alert-list"), alerts, () => alerts.length ? alerts.map((text) => el("p", { class: "notice bad", text })) : [el("p", { class: "notice good", text: "Everything works, and nothing is stuck." })]);
  const seconds = (ms) => ms === null ? "–" : ms >= 1e5 ? "over 10 s" : `under ${ms / 1000} s`;
  const tile = (name, value, facts) => el("div", { class: "card health" }, el("h2", { text: name }), el("p", { class: "value", text: value }),
    el("dl", { class: "facts" }, ...facts.flatMap(([k, v]) => [el("dt", { text: k }), el("dd", { text: v })])));
  const percent = (calls) => calls.calls ? `${Math.round(100 - calls.failed_percent)}% answered` : "Not used yet";
  draw($("health"), [system, Math.floor(Date.now() / 6e4)], () => [
    tile("TMS", percent(tms), [["Calls", tms.calls], ["Failed", tms.failed], ["Half answered", seconds(tms.typical_ms)], ["95% answered", seconds(tms.slowest_ms)]]),
    tile("Changes in the TMS", writes.pending ? `${writes.pending} waiting` : "None waiting", [["Oldest", writes.oldest ? ago(writes.oldest) : "–"], ["Confirmed on a later try", writes.confirmed_later], ["Refused", writes.refused], ["Expired", writes.expired], ["Given up", writes.given_up]]),
    tile("Webhooks", webhooks.accepted ? `${webhooks.accepted} received` : "None yet", [["Last one", webhooks.newest ? ago(webhooks.newest) : "–"], ["Sent twice", webhooks.repeated], ["Refused", webhooks.refused], ["Failed", webhooks.failed]]),
    tile("Reading unclear messages", { on: "AI model on", paused: "AI model paused", off: "Our own reader" }[system.ai_model], [["AI readings", ai.calls], ["AI failed", ai.failed], ["Read by our own", ai.own_reader], ["Suspicious messages", ai.suspicious]]),
    whatsapp && tile("WhatsApp", percent(whatsapp), [["Arrived", whatsapp.arrived], ["Sent, not arrived yet", whatsapp.on_the_way], ["Not delivered", whatsapp.undelivered], ["Waiting to be sent", whatsapp.waiting], ["No answer from Meta", whatsapp.unsure]])].filter(Boolean));
  $("audit").hidden = !audit;
  if (audit && !drawSystem.older) drawAudit(audit.entries);
}

// Work that failed too often. A person decides, and the change keeps its key, so it cannot happen twice.
function drawGivenUp({ writes, webhooks }) {
  const all = [...writes.map((w) => ({ ...w, kind: "writes", name: label(WRITE, w.what) })), ...webhooks.map((w) => ({ ...w, kind: "webhooks", name: `Webhook ${w.what}` }))];
  $("given-up").hidden = !all.length;
  const decide = async (item, step, button) => {
    if (step === "set-aside" && !await ask("Set this aside?", item.kind === "writes" ? "It will not be sent again. We do not know if the TMS did it, so look there first." : "Polling still finds new failed deliveries.", "Set aside", true)) return;
    const ready = busy(button, "Saving...");
    try {
      drawGivenUp(await api(`/api/ops/given-up/${item.kind}/${item.id}/${step}`, {}));
      toast(step === "again" ? "It is tried again within a minute. Nothing is confirmed yet." : "Set aside.");
    } catch (error) { failed(error); }
    ready();
  };
  draw($("given-up-table"), [all, me.role], () => [el("table", {}, el("thead", {}, el("tr", {}, ...["What", "Parcel", "Tries", "Last problem", "Since", ""].map((text) => el("th", { scope: "col", text })))),
    el("tbody", {}, ...all.map((item) => el("tr", {}, el("th", { scope: "row", text: item.name }),
      el("td", {}, item.conversation_id ? el("a", { href: `#${item.conversation_id}`, class: "code", text: item.awb }) : el("span", { class: "code", text: item.awb })),
      el("td", { text: item.attempts }), el("td", { class: "soft", text: item.problem }), el("td", { class: "soft nowrap", text: `${dayLabel(item.at)}, ${clock(item.at)}` }),
      el("td", {}, may("agent") && el("div", { class: "row-buttons" },
        el("button", { text: "Try again", "data-key": `again-${item.kind}-${item.id}`, onclick: (event) => decide(item, "again", event.currentTarget) }),
        el("button", { text: "Set aside", "data-key": `aside-${item.kind}-${item.id}`, onclick: (event) => decide(item, "set-aside", event.currentTarget) })))))))]);
}

function drawAudit(entries) {
  drawAudit.entries = entries;
  $("audit-more").hidden = entries.length < 50 || entries.length % 50;
  draw($("audit-table"), entries, () => entries.length ? [el("table", {}, el("thead", {}, el("tr", {}, ...["When", "Who", "What", "Where", "Details"].map((text) => el("th", { scope: "col", text })))),
    el("tbody", {}, ...entries.map((e) => el("tr", {}, el("td", { class: "soft nowrap", text: `${dayLabel(e.at)}, ${clock(e.at)}` }), el("td", { text: e.who }), el("td", { text: label(AUDIT, e.action) }),
      el("td", { class: "code", text: e.target }), el("td", { class: "soft", text: detail(e.detail) })))))] : [el("p", { class: "soft", text: "Nothing yet." })]);
}

$("audit-more").addEventListener("click", async () => {
  const ready = busy($("audit-more"), "Loading...");
  try {
    drawSystem.older = true;
    drawAudit([...drawAudit.entries, ...(await api(`/api/ops/audit?before=${drawAudit.entries.at(-1).id}`)).entries]);
  } catch (error) { failed(error); }
  ready();
});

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

// -- one conversation ----------------------------------------------------------------------

// What the server is still working on, per conversation. Its buttons stay off until the answer
// is here, also when the desk looks at another conversation in between.
const running = new Map();
const drafts = new Map(); // half-written messages, kept when the desk looks elsewhere
const SLOW = { tms: "The TMS is slow. Still waiting for its answer, so nothing is confirmed yet.", us: "Still working. This takes longer than usual." };

const doer = (name, text, doing, more = {}) => el("button", { text, "data-does": name, "data-label": text, "data-doing": doing, ...more });

function showRunning() {
  const now = running.get(view.id);
  document.querySelectorAll("[data-does]").forEach((button) => {
    const mine = button.dataset.does === now;
    button.disabled = Boolean(now) || "wait" in button.dataset;
    button.setAttribute("aria-busy", String(mine));
    button.textContent = mine ? button.dataset.doing : button.dataset.label;
  });
  if ($("reply")) $("reply").readOnly = now === "send";
}

// Do one thing for the open conversation. Success is only shown once the server has confirmed it. Returns the error, if any.
async function act(name, path, body = {}, done = "", slow = SLOW.us) {
  const id = view.id;
  if (running.has(id)) return new Error("busy");
  running.set(id, name);
  showRunning();
  const waiting = setTimeout(() => toast(slow, "working"), 4000);
  let problem = null;
  try {
    const talk = await api(`/api/ops/conversations/${id}/${path}`, body);
    if (id === view.id) drawTalk(talk);
    toast(done);
  } catch (error) {
    problem = error;
    if (error.confirm || error.owner) toast(""); else failed(error);
  }
  clearTimeout(waiting);
  running.delete(id);
  showRunning();
  refresh();
  return problem;
}

function drawTalk(c) {
  const frame = `${c.id} ${c.status} ${c.assigned_to}`; // rebuilt only when the owner changes, so typing is never interrupted
  if (view.frame !== frame) {
    view.frame = frame;
    const madeUp = c.source === "demo";
    const ours = isOurs(c);
    const why = c.timeline.findLast((e) => e.event === "CONVERSATION_NEEDS_DESK")?.detail;
    $("talk").replaceChildren(
      el("header", {},
        el("button", { class: "plain back", "aria-label": "Back to the list", onclick: () => { location.hash = "conversations"; } }, icon("back")),
        el("div", {}, el("h2", { text: c.name || "Customer" }), el("p", { class: "soft small" }, el("span", { class: `slip ${c.status}`, text: label(STATUS, c.status) }), el("span", { class: "code", text: c.awb }), c.channel === "whatsapp" && el("span", { text: "on WhatsApp" }))),
        ours && doer("hand-back", "Hand back", "Handing back...", { title: "Let the agent continue", onclick: () => act("hand-back", "hand-back", {}, "The agent has the conversation again.") }),
        !madeUp && c.channel === "web" && !c.forgotten && may("agent") && el("button", { class: "plain", title: "The customer's link", "aria-label": "The customer's link", onclick: () => customerLink(c.id) }, icon("open")),
        el("button", { class: "plain info", "aria-label": "Shipment details", onclick: () => $("console").classList.toggle("show-side") }, icon("info"))),
      el("div", { id: "messages", class: "messages", role: "log", "aria-label": "Messages", tabindex: "0" }),
      ours ? composer(c) : el("div", { class: "foot" }, el("div", { class: "owner" },
        el("span", { text: madeUp ? "A made-up customer, so nothing can be changed here. The agent's answers are real." : c.status === "opted_out" ? "This customer opted out. Nobody may message them again." : c.status === "needs_desk" ? `Needs a person${why ? `: ${why}` : ""}.` : c.status === "human" ? `${c.assigned_to || "A person"} has this conversation.` : "The agent is handling this conversation." }),
        !madeUp && may("agent") && c.status !== "opted_out" && !c.forgotten && doer("take-over", "Take over", "Taking over...", { class: "main", onclick: takeOver }))));
  }
  drawMessages($("messages"), c.messages.map((m) => ({ ...m, from: m.sender })), (m) => m.from !== "customer", (m) => [{ agent: "Agent", desk: "Desk" }[m.from], SENT[m.delivery]].filter(Boolean).join(", "));
  drawSide(c);
  showRunning();
}

const isOurs = (c) => c.status === "human" && c.assigned_to === me.name && may("agent") && c.source !== "demo";

// If a colleague has it, the server says who, and it is only taken from them on purpose.
async function takeOver() {
  const problem = await act("take-over", "take-over");
  if (problem?.owner && await ask(`Take it from ${problem.owner}?`, `${problem.owner} has this conversation. They cannot write to the customer any more once you take it.`, "Take over")) {
    if ((await act("take-over", "take-over", { take_from: problem.owner }))?.owner) toast("Somebody else took it a moment ago.", "bad");
  }
  $("reply")?.focus();
}

function composer(c) {
  const box = el("textarea", { oninput: () => drafts.set(c.id, box.value), id: "reply", rows: "1", maxlength: "1000", placeholder: `Message ${c.name || "the customer"}`, "aria-label": "Message the customer" });
  const form = el("form", { class: "composer foot", onsubmit: sendMessage }, box, doer("send", "Send", "Sending...", { class: "main" }));
  box.value = drafts.get(c.id) || "";
  sendOnEnter(box);
  return form;
}

async function sendMessage(event) {
  event.preventDefault();
  const id = view.id;
  const text = $("reply").value.trim();
  if (!text || running.has(id)) return;
  let problem = await act("send", "messages", { text });
  if (problem?.confirm && await ask("This mentions money off", "Nobody may promise a discount, a refund or free delivery. Send it only if you are saying no.", "Send anyway", true)) {
    problem = await act("send", "messages", { text, sure: true });
  }
  if (!problem) drafts.delete(id);
  if (id !== view.id || !$("reply")) return;
  if (!problem) $("reply").value = "";
  $("reply").focus();
}

function drawSide(c) {
  draw($("side"), [c.id, c.status, c.booked, c.done, c.timeline.length, c.pending_writes, c.language, c.outcome, c.assigned_to, c.forgotten, c.priority, c.resolution, c.notes, me.role], () => {
    const mine = may("agent") && c.source !== "demo";
    const online = !c.done.includes("prepaid") && c.may.includes("prepaid");
    const facts = { AWB: c.awb, Reason: label(REASON, c.reason), "Courier said": c.order.remark, Brand: c.brand, Item: c.order.item, "To collect": `${rupees(c.order.amount)} in cash`,
      City: c.order.city, Language: label(LANGUAGE, c.language), Address: c.done.includes("address") && c.new_address, "Next attempt": c.booked ? slotText(c.booked.date, c.booked.slot) : "Not booked",
      Parcel: c.outcome && c.outcome !== "booked" && `${OUTCOME[c.outcome]}, ${dayLabel(c.outcome_at).toLowerCase()}`,
      "Ended by a person": c.resolution && label(RESOLUTION, c.resolution) };
    if (c.done.includes("prepaid")) facts["To collect"] = `${rupees(c.order.amount)}, paying online`;
    const canAct = isOurs(c) && !c.done.includes("rto");
    const forDesk = c.status === "needs_desk" || c.status === "human";
    const who = [...new Set([...(me.workers || me.people), c.assigned_to].filter(Boolean))];
    const chosen = $("slot")?.value; // this part is redrawn when the timeline grows; the choice must survive that
    const slots = c.bookable.flatMap((d) => d.slots.map((slot) => `${d.date} ${slot}`)).map((value) =>
      el("option", { value, text: slotText(...value.split(" ")), selected: value === chosen ? "" : null }));
    const wait = c.pending_writes.length ? "" : null; // the TMS has not confirmed the last change yet
    const ended = $("resolution")?.value || (c.done.includes("rto") ? "returned" : c.booked ? "booked" : "informed");
    const resolved = () => [el("h3", { text: "End the case" }), el("div", { class: "act ending" },
      el("select", { id: "resolution", "data-key": "resolution", "aria-label": "How it ended" }, ...Object.entries(RESOLUTION).map(([value, text]) => el("option", { value, text, selected: value === ended ? "" : null }))),
      doer("resolve", "Mark resolved", "Saving...", { type: "button", onclick: () => act("resolve", "resolve", { resolution: $("resolution").value }, "Marked resolved.") }))];
    const note = $("note")?.value || "";
    const noting = running.get(c.id) === "note" ? "" : note;
    return [
      el("h3", { text: "Shipment" }),
      el("dl", { class: "facts" }, ...Object.entries(facts).filter(([, v]) => v).flatMap(([k, v]) => [el("dt", { text: k }), el("dd", { text: v })])),
      c.pending_writes.length && el("p", { class: "notice", text: "Waiting for the TMS to confirm a change. It is retried automatically. You can book again once it is confirmed." }),
      forDesk && el("h3", { text: "Whose case" }),
      forDesk && el("select", { id: "assigned", "data-key": "assigned", "aria-label": "Whose case", disabled: mine ? null : "", onchange: () => act("assign", "assign", { to: $("assigned").value }, "Saved.") },
        ...["", ...who].map((name) => el("option", { value: name, text: name || "Nobody yet", selected: name === c.assigned_to ? "" : null }))),
      forDesk && mine && el("label", { class: "check" }, el("input", { type: "checkbox", "data-key": "urgent", checked: c.priority === "high" ? "" : null, onchange: (event) => act("priority", "priority", { priority: event.currentTarget.checked ? "high" : "normal" }, "Saved.") }), "Urgent: first in the list"),
      canAct && el("h3", { text: "Act for the customer" }),
      canAct && el("form", { class: "act", onsubmit: (event) => { event.preventDefault(); const [date, slot] = $("slot").value.split(" "); act("book", "actions", { action: "reattempt", date, slot }, `Re-attempt booked for ${slotText(date, slot)}.`, SLOW.tms); } },
        el("select", { id: "slot", "data-key": "slot", "aria-label": "Day and time" }, ...slots),
        doer("book", "Book re-attempt", "Booking in the TMS...", { class: "main", "data-wait": wait }),
        doer("return", "Return order", "Returning...", { type: "button", class: "danger", "data-wait": wait, onclick: async () => {
          if (await ask("Send this order back?", "The courier will return it to the brand, and it will not be delivered.", "Return order", true)) act("return", "actions", { action: "rto" }, "Return confirmed.", SLOW.tms);
        } }), online && doer("prepaid", "Online payment", "Switching...", { type: "button", "data-wait": wait, onclick: async () => {
          if (await ask("Switch to online payment?", "The customer gets a payment link from the TMS, and the courier collects no cash.", "Switch")) act("prepaid", "actions", { action: "prepaid" }, "Switched. The payment link goes to the customer now.", SLOW.tms);
        } }), doer("address", "Correct address", "Changing...", { type: "button", "data-wait": wait, onclick: () => editAddress(c) })),
      ...(isOurs(c) ? resolved() : []),
      (c.notes.length || (mine && !c.forgotten)) && el("h3", { text: "Notes for colleagues" }),
      ...c.notes.map((n) => el("div", { class: "note" }, el("p", { text: n.text }), el("p", { class: "small soft", text: `${n.who}, ${dayLabel(n.at).toLowerCase()} ${clock(n.at)}` }))),
      mine && !c.forgotten && el("form", { class: "noting", onsubmit: async (event) => { event.preventDefault(); const text = $("note").value.trim(); if (text && !await act("note", "notes", { text }, "Note saved.") && $("note")) $("note").value = ""; } },
        el("textarea", { id: "note", "data-key": "note", rows: "2", maxlength: "1000", "aria-label": "Note for colleagues", placeholder: "The customer never sees this", text: noting }),
        doer("note", "Add note", "Saving...", {})),
      el("h3", { text: "Timeline" }),
      el("ol", { class: "route" }, ...c.timeline.map((e) => el("li", { class: mood(e.event) }, document.createTextNode(label(EVENT, e.event)),
        el("div", { class: "small soft", text: [`${dayLabel(e.at)} ${clock(e.at)}`, detail(e.detail), SAID[e.source], e.said_at && `it happened ${dayLabel(e.said_at).toLowerCase()} ${clock(e.said_at)}`].filter(Boolean).join(", ") })))),
      me.may_delete && c.source !== "demo" && !c.forgotten && doer("delete", "Delete personal data", "Deleting...", { class: "danger", onclick: async () => {
        if (await ask("Delete this customer's data?", "Their messages, name, address and number are deleted for good, in all their chats, and their links end. The figures and an opt-out stay.", "Delete", true)) act("delete", "delete-personal-data", {}, "Deleted.");
      } }),
    ];
  });
}

// A link is shown once, when it is made: the server keeps only a hash of its key.
async function customerLink(id) {
  $("link-open").hidden = $("link-copy").hidden = true;
  $("link-error").textContent = "";
  $("link-about").textContent = "Making a link...";
  $("link-end").onclick = async () => {
    const ready = busy($("link-end"), "Ending...");
    try {
      const { revoked } = await api(`/api/ops/conversations/${id}/revoke-links`, {});
      $("link-dialog").close();
      toast(revoked === 1 ? "One link ended. It opens nothing any more." : `${revoked} links ended. They open nothing any more.`);
    } catch (error) { $("link-error").textContent = error.message; }
    ready();
  };
  $("link-dialog").showModal();
  try {
    const { link, expires_at: ends, links } = await api(`/api/ops/conversations/${id}/chat-link`, {});
    const address = new URL(link, location.href).href;
    $("link-open").href = address;
    $("link-copy").onclick = async () => {
      try { await navigator.clipboard.writeText(address); $("link-copy").textContent = "Copied"; } catch { $("link-error").textContent = "Your browser does not allow copying. Open the chat and copy its address."; }
    };
    $("link-copy").textContent = "Copy link";
    $("link-about").textContent = `Whoever has this link can read this chat and write as the customer. It works until ${new Date(ends).toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" })}.${links > 1 ? ` ${links - 1} older ${links === 2 ? "link still works" : "links still work"}.` : ""}`;
    $("link-open").hidden = $("link-copy").hidden = false;
  } catch (error) {
    $("link-about").textContent = "";
    $("link-error").textContent = error.message;
  }
}

function editAddress(c) {
  $("address-form").reset();
  $("address-error").textContent = "";
  $("address-dialog").showModal();
  $("address-form").onsubmit = async (event) => {
    event.preventDefault();
    if (view.id !== c.id) return $("address-dialog").close();
    const address = { line1: $("address-line1").value.trim(), landmark: $("address-landmark").value.trim(), pincode: $("address-pincode").value.trim() };
    const ready = busy($("address-save"), "Changing...");
    const problem = await act("address", "actions", { action: "address", address }, "Address changed in the TMS. Now book a day.", SLOW.tms);
    ready();
    if (problem) $("address-error").textContent = problem.message; else $("address-dialog").close();
  };
}

// -- controls ----------------------------------------------------------------------------------

function fill(select, all, names) {
  const chosen = select.value;
  select.replaceChildren(el("option", { value: "", text: all }), ...Object.entries(names).map(([value, text]) => el("option", { value, text })));
  select.value = chosen;
}

$("sign-in").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("sign-in-error").textContent = "";
  const ready = busy($("sign-in").querySelector(".main"), "Signing in...");
  try {
    await api("/api/ops/sign-in", { name: $("name").value, password: $("password").value });
    $("password").value = "";
    signedIn(await api("/api/ops/me"));
  } catch (error) { $("sign-in-error").textContent = error.message; $("password").select(); }
  ready();
});
$("sign-out").addEventListener("click", () => api("/api/ops/sign-out", {}).then(signedOut, failed));
function choose(kind, value) { // the pressed button in a group
  view[kind] = value;
  document.querySelectorAll(`[data-${kind}]`).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset[kind] === value)));
}
function chooseSource(source) {
  view.chosen = true;
  choose("source", source);
  kept.set("source", source);
  view.status = "";
  view.limit = PAGE;
  $("console").classList.add("loading");
  if (view.id) location.hash = "conversations"; else refresh();
}
document.querySelectorAll("[data-source]").forEach((button) => button.addEventListener("click", () => chooseSource(button.dataset.source)));
document.querySelectorAll("[data-split]").forEach((button) => button.addEventListener("click", () => { choose("split", button.dataset.split); if (drawMatrix.groups) drawMatrix(drawMatrix.groups); }));
$("brand-cancel").addEventListener("click", closeBrand);
$("brand-dialog").addEventListener("cancel", (event) => { event.preventDefault(); closeBrand(); }); // Escape
$("brand-dialog").addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") { event.preventDefault(); if (may("admin")) $("brand-form").requestSubmit(); }
});
document.querySelectorAll("[data-only]").forEach((button) => button.addEventListener("click", () => { choose("only", button.dataset.only); reload(); }));
FILTERS.forEach((f) => $(f).addEventListener("change", () => { $(f).classList.toggle("on", Boolean($(f).value)); reload(); }));
$("search").addEventListener("input", () => { clearTimeout(refresh.typing); refresh.typing = setTimeout(reload, 250); });
$("list").addEventListener("keydown", (event) => { // arrow keys walk the list
  const next = { ArrowDown: "nextElementSibling", ArrowUp: "previousElementSibling" }[event.key];
  const row = next && document.activeElement[next];
  if (row?.matches(".row")) { event.preventDefault(); row.focus(); }
});
document.addEventListener("click", (event) => { // on a narrow screen, a click outside closes the details
  if ($("console").classList.contains("show-side") && !event.target.closest(".side, .info, dialog")) $("console").classList.remove("show-side");
});
window.addEventListener("hashchange", route);

$("new-test").addEventListener("click", async () => {
  $("test-link").hidden = true;
  $("test-create").hidden = false;
  $("test-error").textContent = "";
  $("test-dialog").showModal();
  const { brands } = await api("/api/ops/brands").catch(() => ({ brands: [] }));
  fill($("test-brand"), "Any brand", Object.fromEntries(brands.filter((b) => b.active).map((b) => [b.name, b.name])));
});
$("address-cancel").addEventListener("click", () => $("address-dialog").close());
$("link-close").addEventListener("click", () => $("link-dialog").close());
$("link-open").addEventListener("click", () => $("link-dialog").close());
$("test-cancel").addEventListener("click", () => $("test-dialog").close());
$("test-link").addEventListener("click", () => $("test-dialog").close());
$("test-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = $("test-create");
  const ready = busy(button, "Creating...");
  const slow = setTimeout(() => { $("test-slow").hidden = false; }, 4000);
  $("test-error").textContent = "";
  try {
    const { id, link } = await api("/api/ops/test-shipments", { brand: $("test-brand").value, reason: $("test-reason").value, language: $("test-language").value });
    $("test-link").href = link; // a plain link: browsers block tabs opened by script
    $("test-link").hidden = false;
    button.hidden = true;
    $("test-link").focus();
    choose("source", "test");
    view.status = "";
    choose("only", "");
    location.hash = id;
  } catch (error) { $("test-error").textContent = error.message; }
  clearTimeout(slow);
  $("test-slow").hidden = true;
  ready();
});

fill($("reason"), "All reasons", REASON);
fill($("language"), "All languages", LANGUAGE);
fill($("test-brand"), "Any brand", {});
$("test-reason").replaceChildren(...Object.entries(REASON).map(([value, text]) => el("option", { value, text })));
$("toast").addEventListener("click", () => { $("toast").hidden = true; });
start();
repeat(4, () => refresh(true));
