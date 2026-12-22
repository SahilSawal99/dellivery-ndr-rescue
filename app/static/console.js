const STATUS = { needs_desk: "Needs a person", waiting: "In progress", human: "With the desk", resolved: "Resolved", closed: "Closed", opted_out: "Opted out" };
const REASON = { CUSTOMER_NOT_REACHABLE: "Not reachable", ADDRESS_ISSUE: "Address problem", FUTURE_DELIVERY_REQUESTED: "Asked for later", CUSTOMER_REFUSED: "Refused", COD_NOT_READY: "Cash not ready" };
const LANGUAGE = { en: "English", hinglish: "Hinglish", hi: "Hindi", ta: "Tamil" };
const EVENT = {
  NDR_RECEIVED: "Delivery failed", CUSTOMER_CONTACTED: "Customer contacted", REMINDER_SENT: "Reminder sent",
  TMS_REATTEMPT_OK: "Re-attempt booked", TMS_ADDRESS_OK: "Address updated", TMS_PREPAID_OK: "Switched to online payment",
  TMS_RTO_OK: "Return confirmed", TMS_OPT_OUT_OK: "Opt-out recorded in the TMS", TMS_REATTEMPT_REJECTED: "TMS refused the re-attempt",
  TMS_ADDRESS_REJECTED: "TMS refused the address", TMS_PREPAID_REJECTED: "TMS refused the payment change", TMS_RTO_REJECTED: "TMS refused the return",
  DESK_WROTE: "Desk wrote to the customer", DESK_ASKED_FOR_REATTEMPT: "Desk asked for a re-attempt", DESK_ASKED_FOR_RETURN: "Desk asked for a return",
  DESK_TOOK_OVER: "Desk took over", DESK_HANDED_BACK: "Handed back to the agent", DESK_RESOLVED: "Marked resolved by the desk",
  CONVERSATION_NEEDS_DESK: "Passed to the desk", CONVERSATION_RESOLVED: "Resolved", CONVERSATION_CLOSED: "Closed politely",
  CONVERSATION_WAITING: "Conversation reopened", CONVERSATION_OPTED_OUT: "Customer opted out",
};
const FILTERS = ["reason", "language", "brand"];
const PAGES = { dashboard: "Dashboard", conversations: "Conversations", brands: "Brands" };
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
const view = { page: "", split: "reason", source: "pilot", status: "", id: undefined, frame: "" };

const label = (names, key) => names[key] || key;
const slotText = (date, slot) => `${new Date(date + "T00:00").toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" })}, ${slot}`;
const mood = (event) => event.endsWith("_OK") || event.endsWith("RESOLVED") ? "good" : event.endsWith("REJECTED") || event === "CONVERSATION_NEEDS_DESK" ? "bad" : "";
const detail = (text) => /^\d{4}-\d\d-\d\d \w+$/.test(text) ? slotText(...text.split(" ")) : label({ ...REASON, ...LANGUAGE }, text);

// Redraw a part of the page only when its data changed, and give the keyboard focus back.
function draw(node, data, build) {
  const version = JSON.stringify(data);
  if (node.dataset.version === version) return;
  node.dataset.version = version;
  const focused = node.contains(document.activeElement) && document.activeElement.dataset.key;
  node.replaceChildren(...build().filter(Boolean));
  if (focused) node.querySelector(`[data-key="${CSS.escape(focused)}"]`)?.focus();
}

function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { $("toast").hidden = true; }, 5000);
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
  if (error.status === 401) signedOut(); else toast(error.message);
}

// -- signing in -------------------------------------------------------------------

async function signedOut() {
  $("console").hidden = true;
  $("gate").hidden = false;
  $("password").focus();
  const { demo_password: demo, names } = await api("/api/ops/sign-in").catch(() => ({}));
  $("name").hidden = $("name-label").hidden = !names;
  $("hint").hidden = !demo;
  if (demo) $("hint").replaceChildren("Reviewing the project? The demo password is ", el("strong", { text: demo }), names ? " (leave the name empty)." : "");
}

function signedIn() {
  $("gate").hidden = true;
  $("console").hidden = false;
  route();
}

// -- loading -----------------------------------------------------------------------

async function refresh() {
  if ($("console").hidden) return;
  const asked = view.id;
  const query = new URLSearchParams({ source: view.source, status: view.status, search: $("search").value });
  FILTERS.forEach((f) => query.set(f, $(f).value));
  try {
    if (view.page === "dashboard") {
      drawDashboard(await api(`/api/ops/dashboard?source=${view.source}`));
      return online(true);
    }
    if (view.page === "brands") {
      const [brands, metrics] = await Promise.all([api("/api/ops/brands"), api(`/api/ops/metrics?source=${view.source}`)]);
      drawWaiting(metrics);
      drawBrands(brands);
      return online(true);
    }
    const [list, metrics, talk] = await Promise.all([
      api(`/api/ops/conversations?${query}`), api(`/api/ops/metrics?source=${view.source}`),
      asked && api(`/api/ops/conversations/${asked}`).catch((error) => { if (error.status !== 404) throw error; return "gone"; })]);
    drawWaiting(metrics);
    drawTabs(metrics);
    drawList(list);
    if (talk === "gone") { location.hash = "conversations"; toast("That conversation no longer exists."); } else if (talk && asked === view.id) drawTalk(talk);
    online(true);
  } catch (error) {
    if (error.status === 401) return signedOut();
    online(false);
  }
}

function online(works) {
  if (refresh.lost === works) toast(works ? "Back online." : "Connection lost. Trying again...");
  else if (!works && refresh.lost === undefined) toast("Connection lost. Trying again...");
  refresh.lost = !works;
  $("live").textContent = works ? "Live" : "No connection";
  $("live").classList.toggle("off", !works);
}

// The page and the open conversation are part of the address, so reload and Back work.
function route() {
  const place = location.hash.slice(1) || "dashboard";
  const id = place in PAGES ? null : place;
  view.page = id ? "conversations" : place;
  $("sources").hidden = view.page === "brands"; // the settings are the same for both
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
    $("talk").replaceChildren(id ? "" : el("div", { class: "nothing" }, el("strong", { text: "No conversation open" }), el("span", { text: "Pick one from the list to read it or take over." })));
  }
  $("console").classList.toggle("show-talk", Boolean(id));
  $("console").classList.remove("show-side");
  document.querySelectorAll(".row").forEach((row) => row.setAttribute("aria-current", String(row.dataset.key === id)));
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
  $("dashboard-about").textContent = view.source === "pilot" ? "Every customer the agent contacted after a failed delivery." : "Conversations started from “Try as a customer” and by automated tests.";
  $("quiet").hidden = !(view.source === "pilot" && m.contacted && !m.replied);
  const { per_rescue: running, per_rescue_with_desk: withDesk } = m.cost;
  const card = (name, value, note, more = {}) => el(more.onclick ? "button" : "div", { class: `card figure ${more.kind || ""}`, title: more.title, onclick: more.onclick, "data-key": more.onclick && name },
    el("span", { class: "name", text: name }), el("span", { class: "value", text: value }), el("span", { class: "soft small", text: note }));
  draw($("cards"), m, () => [
    card("Rescued", m.rescued, `${Math.round(m.rescued_percent)}% of the customers contacted`, { title: "Re-attempt booked and not returned. The sandbox does not report deliveries, so the real figure will be lower." }),
    card("Needs a person", m.status.needs_desk, m.status.needs_desk ? "Open the list" : "Nobody is waiting", { kind: m.status.needs_desk ? "urgent" : "", onclick: () => { view.status = "needs_desk"; location.hash = "conversations"; } }),
    card("Cost per rescue", running === null ? "–" : money(running), running === null ? "Nothing rescued yet" : `${money(withDesk)} with desk time`,
      { title: `${m.messages_sent} messages at WhatsApp prices (this web chat is free) and ${m.handed_to_desk} cases for the desk, using estimated staff costs. Hosting is not included.` }),
    card("Time to resolve", duration(m.median_minutes_to_resolve), "Typical, from first message to outcome", { title: "Median" })]);

  draw($("funnel"), m, () => [["Contacted", m.contacted], ["Replied", m.replied], ["Resolved", m.resolved], ["Rescued", m.rescued]].map(([name, count]) =>
    el("div", { class: "step", title: `${name}: ${count} of ${m.contacted} customers, ${share(count, m.contacted)}%` },
      el("span", { text: name }), bar(share(count, m.contacted)), el("b", { text: count }))).concat(
    el("p", { class: "soft small", text: m.returned ? `${m.returned} sent back to the brand, as the customer asked.` : "No order was sent back." })));

  draw($("activity"), [activity, Math.floor(Date.now() / 6e4)], () => activity.length ? activity.map((a) => el("button", { class: "event", "data-key": `event-${a.id}`, onclick: () => { location.hash = a.conversation_id; } },
    el("span", { class: `dot ${mood(a.event)}` }),
    el("span", {}, el("strong", { text: label(EVENT, a.event) }), el("span", { class: "soft small", text: [`${a.name || "Customer"}, ${a.brand}`, detail(a.detail)].filter(Boolean).join(", ") })),
    el("time", { class: "soft small", datetime: a.at, text: ago(a.at) }))) : [el("p", { class: "soft", text: "Nothing has happened yet." })]);

  drawMatrix(groups);
}

function drawMatrix(groups) {
  drawMatrix.groups = groups;
  const by = view.split;
  const names = { reason: REASON, language: LANGUAGE, brand: {} }[by];
  const part = (row, key) => el("td", {}, el("div", { class: "part", title: `${row[key]} of ${row.customers} customers` }, bar(share(row[key], row.customers)), el("span", { text: `${share(row[key], row.customers)}%` })));
  draw($("matrix"), [by, groups[by]], () => groups[by].length ? [el("table", {},
    el("thead", {}, el("tr", {}, ...[{ reason: "Why it failed", language: "Language", brand: "Brand" }[by], "Customers", "Replied", "Rescued", "Returned", by === "reason" && "What the agent does"]
      .filter(Boolean).map((text, n) => el("th", { scope: "col", class: n === 1 || n === 4 ? "number" : "", text })))),
    el("tbody", {}, ...groups[by].map((row) => el("tr", {}, el("th", { scope: "row", text: label(names, row.name) }), el("td", { class: "number", text: row.customers }), part(row, "replied"), part(row, "rescued"),
      el("td", { class: "number", text: row.returned }), by === "reason" && el("td", { class: "soft", text: DOES[row.name] || "" })))))]
    : [el("p", { class: "soft", text: "No customers yet." })]);
}

// -- settings per brand ------------------------------------------------------------------

function drawBrands({ brands, examples }) {
  draw($("brand-table"), brands, () => brands.length ? [el("table", {},
    el("thead", {}, el("tr", {}, ...["Brand", "Tone", "Answers in", "Online payment", "Address changes", "Returns", ""].map((text) => el("th", { scope: "col", text })))),
    el("tbody", {}, ...brands.map((b) => el("tr", {}, el("th", { scope: "row", text: b.name }), el("td", { text: TONE[b.tone] }),
      el("td", { text: b.languages.length === Object.keys(LANGUAGE).length ? "All four languages" : b.languages.map((l) => LANGUAGE[l]).join(", ") }),
      ...Object.entries(MAY).map(([action, may]) => el("td", {}, b.actions.includes(action) ? may.on : el("span", { class: "slip", text: may.no }))),
      el("td", { class: "number" }, el("button", { text: "Edit", "data-key": `edit-${b.name}`, "aria-label": `Edit ${b.name}`, title: b.changed_at && `Changed ${dayLabel(b.changed_at)}${b.changed_by && ` by ${b.changed_by}`}`, onclick: () => editBrand(b, examples) }))))))]
    : [el("p", { class: "soft", text: "A brand appears here with its first failed delivery." })]);
}

function option(type, name, value, checked, title, note) {
  return el("label", { class: "option" }, el("input", { type, name, value, checked: checked ? "" : null }), el("span", {}, el("strong", { text: title }), note && el("span", { class: "soft small", text: note })));
}

function editBrand(brand, examples) {
  const show = (b) => {
    $("brand-tones").replaceChildren(...Object.entries(TONE).map(([tone, name]) => option("radio", "tone", tone, b.tone === tone, name, examples[tone].replace("{brand}", brand.name))));
    $("brand-languages").replaceChildren(...Object.entries(LANGUAGE).map(([key, name]) => option("checkbox", "language", key, b.languages.includes(key), name)));
    $("brand-actions").replaceChildren(...Object.entries(MAY).map(([key, may]) => option("checkbox", "action", key, b.actions.includes(key), may.name, may.off)));
  };
  show(brand);
  $("brand-title").textContent = brand.name;
  $("brand-error").textContent = "";
  $("brand-standard").onclick = () => show({ tone: "friendly", languages: Object.keys(LANGUAGE), actions: Object.keys(MAY) });
  $("brand-form").onsubmit = async (event) => {
    event.preventDefault();
    const chosen = new FormData($("brand-form"));
    if (!chosen.has("language")) { $("brand-error").textContent = "Choose at least one language."; return; }
    $("brand-save").disabled = true;
    try {
      drawBrands(await api("/api/ops/brands", { name: brand.name, tone: chosen.get("tone"), languages: chosen.getAll("language"), actions: chosen.getAll("action") }));
      $("brand-dialog").close();
      toast(`Saved for ${brand.name}.`);
    } catch (error) { if (error.status === 401) { $("brand-dialog").close(); signedOut(); } else $("brand-error").textContent = error.message; }
    $("brand-save").disabled = false;
  };
  $("brand-dialog").showModal();
}

function drawTabs(m) {
  const total = Object.values(m.status).reduce((a, b) => a + b, 0);
  draw($("tabs"), [m.status, view.status], () => [["", "All", total], ...Object.entries(STATUS).map(([key, name]) => [key, name, m.status[key]])]
    .filter(([key, , count]) => count || !key || key === "needs_desk" || key === view.status).map(([key, name, count]) =>
    el("button", { "data-key": `tab-${key}`, "aria-pressed": String(view.status === key), class: key === "needs_desk" && count ? "alert" : "",
      onclick: () => { view.status = key; refresh(); } }, document.createTextNode(name), el("b", { text: count }))));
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
      el("span", {}, el("span", { class: "small soft", text: `${label(REASON, c.reason)}, ${label(LANGUAGE, c.language)}` }), el("span", { class: `slip ${c.status}`, text: label(STATUS, c.status) })))),
    total > conversations.length && el("p", { class: "more", text: `Showing the latest ${conversations.length} of ${total}. Use search or filters to find others.` }),
  ] : [el("div", { class: "nothing" }, el("strong", { text: view.status === "needs_desk" ? "Nobody is waiting" : "Nothing here" }),
    el("span", { text: view.status === "needs_desk" ? "The agent is handling every conversation." : view.source === "test" ? "Use “Try as a customer” to start one." : "Try another status or clear the filters." }))]);
}

// -- one conversation ----------------------------------------------------------------------

const act = async (path, body, done) => {
  try {
    drawTalk(await api(`/api/ops/conversations/${view.id}/${path}`, body || {}));
    if (done) toast(done);
    refresh();
  } catch (error) { failed(error); refresh(); }
};

function drawTalk(c) {
  const frame = `${c.id} ${c.status}`; // rebuilt only when the owner changes, so typing is never interrupted
  if (view.frame !== frame) {
    view.frame = frame;
    const ours = c.status === "human";
    $("talk").replaceChildren(
      el("header", {},
        el("button", { class: "plain back", "aria-label": "Back to the list", onclick: () => { location.hash = "conversations"; } }, icon("back")),
        el("div", {}, el("h2", { text: c.name || "Customer" }), el("p", { class: "soft small" }, el("span", { class: `slip ${c.status}`, text: label(STATUS, c.status) }), el("span", { class: "code", text: c.awb }))),
        ours && el("button", { text: "Hand back", title: "Let the agent continue", onclick: () => act("hand-back", null, "The agent has the conversation again.") }),
        el("a", { class: "button plain", href: `/chat/${c.id}`, target: "_blank", rel: "noopener", title: "See what the customer sees", "aria-label": "Open the customer's view" }, icon("open")),
        el("button", { class: "plain info", "aria-label": "Shipment details", onclick: () => $("console").classList.toggle("show-side") }, icon("info"))),
      el("div", { id: "messages", class: "messages", role: "log", "aria-label": "Messages", tabindex: "0" }),
      ours ? composer(c) : el("div", { class: "foot" }, el("div", { class: "owner" },
        el("span", { text: c.status === "opted_out" ? "This customer opted out. Nobody may message them again." : c.status === "needs_desk" ? "The agent has asked for a person." : "The agent is handling this conversation." }),
        c.status !== "opted_out" && el("button", { class: "main", text: "Take over", onclick: async () => { await act("take-over"); $("reply")?.focus(); } }))));
  }
  drawMessages($("messages"), c.messages.map((m) => ({ ...m, from: m.sender })), (m) => m.from !== "customer", (m) => ({ agent: "Agent", desk: "Desk" })[m.from]);
  drawSide(c);
}

function composer(c) {
  const box = el("textarea", { id: "reply", rows: "1", maxlength: "1000", placeholder: `Message ${c.name || "the customer"}`, "aria-label": "Message the customer" });
  const form = el("form", { class: "composer foot", onsubmit: sendMessage }, box, el("button", { class: "main", text: "Send" }));
  sendOnEnter(box);
  return form;
}

async function sendMessage(event) {
  event.preventDefault();
  const text = $("reply").value.trim();
  if (!text) return;
  const send = (sure) => api(`/api/ops/conversations/${view.id}/messages`, { text, sure });
  try {
    let c;
    try { c = await send(false); } catch (error) {
      if (!error.confirm) throw error;
      if (!await ask("This mentions money off", "Nobody may promise a discount, a refund or free delivery. Send it only if you are saying no.", "Send anyway", true)) return $("reply").focus();
      c = await send(true);
    }
    $("reply").value = "";
    drawTalk(c);
    $("reply")?.focus();
  } catch (error) { failed(error); }
}

function drawSide(c) {
  draw($("side"), [c.id, c.status, c.booked, c.done, c.timeline.length, c.pending_writes, c.language], () => {
    const facts = { AWB: c.awb, Reason: label(REASON, c.reason), "Courier said": c.order.remark, Brand: c.brand, Item: c.order.item, "To collect": `${rupees(c.order.amount)} in cash`,
      City: c.order.city, Language: label(LANGUAGE, c.language), "Next attempt": c.booked ? slotText(c.booked.date, c.booked.slot) : "Not booked" };
    if (c.done.includes("prepaid")) facts["To collect"] = `${rupees(c.order.amount)}, paying online`;
    const canAct = c.status === "human" && !c.done.includes("rto");
    const slots = c.bookable.flatMap((d) => d.slots.map((slot) => el("option", { value: `${d.date} ${slot}`, text: slotText(d.date, slot) })));
    const resolved = () => el("button", { type: "button", text: "Mark resolved", onclick: () => act("resolve", null, "Marked resolved.") });
    return [
      el("h3", { text: "Shipment" }),
      el("dl", { class: "facts" }, ...Object.entries(facts).filter(([, v]) => v).flatMap(([k, v]) => [el("dt", { text: k }), el("dd", { text: v })])),
      c.pending_writes.length && el("p", { class: "notice", text: "Waiting for the TMS to confirm a change. It is retried automatically, so please do not book it again." }),
      c.status === "human" && el("h3", { text: "Act for the customer" }),
      canAct && el("form", { class: "act", onsubmit: (event) => { event.preventDefault(); const [date, slot] = $("slot").value.split(" "); act("actions", { action: "reattempt", date, slot }, `Re-attempt booked for ${slotText(date, slot)}.`); } },
        el("select", { id: "slot", "aria-label": "Day and time" }, ...slots),
        el("button", { class: "main", text: "Book re-attempt" }),
        el("button", { type: "button", class: "danger", text: "Return order", onclick: async () => {
          if (await ask("Send this order back?", "The courier will return it to the brand, and it will not be delivered.", "Return order", true)) act("actions", { action: "rto" }, "Return confirmed.");
        } }), resolved()),
      c.status === "human" && !canAct && el("div", { class: "act" }, resolved()),
      el("h3", { text: "Timeline" }),
      el("ol", { class: "route" }, ...c.timeline.map((e) => el("li", { class: mood(e.event) }, document.createTextNode(label(EVENT, e.event)),
        el("div", { class: "small soft", text: [`${dayLabel(e.at)} ${clock(e.at)}`, detail(e.detail)].filter(Boolean).join(", ") })))),
    ];
  });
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
  try {
    await api("/api/ops/sign-in", { name: $("name").value, password: $("password").value });
    $("password").value = "";
    signedIn();
  } catch (error) { $("sign-in-error").textContent = error.message; $("password").select(); }
});
$("sign-out").addEventListener("click", () => api("/api/ops/sign-out", {}).then(signedOut, failed));
function choose(kind, value) { // the pressed button in a group
  view[kind] = value;
  document.querySelectorAll(`[data-${kind}]`).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset[kind] === value)));
}
function chooseSource(source) {
  choose("source", source);
  view.status = "";
  if (view.id) location.hash = "conversations"; else refresh();
}
document.querySelectorAll("[data-source]").forEach((button) => button.addEventListener("click", () => chooseSource(button.dataset.source)));
document.querySelectorAll("[data-split]").forEach((button) => button.addEventListener("click", () => { choose("split", button.dataset.split); if (drawMatrix.groups) drawMatrix(drawMatrix.groups); }));
$("brand-cancel").addEventListener("click", () => $("brand-dialog").close());
$("see-tests").addEventListener("click", () => chooseSource("test"));
FILTERS.forEach((f) => $(f).addEventListener("change", () => { $(f).classList.toggle("on", Boolean($(f).value)); refresh(); }));
$("search").addEventListener("input", () => { clearTimeout(refresh.typing); refresh.typing = setTimeout(refresh, 250); });
$("list").addEventListener("keydown", (event) => { // arrow keys walk the list
  const next = { ArrowDown: "nextElementSibling", ArrowUp: "previousElementSibling" }[event.key];
  const row = next && document.activeElement[next];
  if (row?.matches(".row")) { event.preventDefault(); row.focus(); }
});
document.addEventListener("click", (event) => { // on a narrow screen, a click outside closes the details
  if ($("console").classList.contains("show-side") && !event.target.closest(".side, .info, dialog")) $("console").classList.remove("show-side");
});
window.addEventListener("hashchange", route);

$("new-test").addEventListener("click", () => {
  $("test-link").hidden = true;
  $("test-create").hidden = false;
  $("test-error").textContent = "";
  $("test-dialog").showModal();
});
$("test-cancel").addEventListener("click", () => $("test-dialog").close());
$("test-link").addEventListener("click", () => $("test-dialog").close());
$("test-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = $("test-create");
  button.disabled = true;
  button.textContent = "Creating...";
  $("test-error").textContent = "";
  try {
    const { id } = await api("/api/ops/test-shipments", { reason: $("test-reason").value, language: $("test-language").value });
    $("test-link").href = `/chat/${id}`; // a plain link: browsers block tabs opened by script
    $("test-link").hidden = false;
    button.hidden = true;
    $("test-link").focus();
    choose("source", "test");
    view.status = "";
    location.hash = id;
  } catch (error) { $("test-error").textContent = error.message; }
  button.disabled = false;
  button.textContent = "Create delivery";
});

fill($("reason"), "All reasons", REASON);
fill($("language"), "All languages", LANGUAGE);
$("test-reason").replaceChildren(...Object.entries(REASON).map(([value, text]) => el("option", { value, text })));
api("/api/ops/metrics").then(signedIn, signedOut);
repeat(4, refresh);
