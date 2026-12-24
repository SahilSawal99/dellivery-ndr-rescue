// The dashboard.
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
