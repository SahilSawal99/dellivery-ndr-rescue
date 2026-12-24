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

// -- the pilot, and who may sign in ----

// Ask for a text before something is done with it. Gives the text, or nothing if they changed their mind.
function write(title, about, labelText, yes, danger = false) {
  $("write-form").reset();
  $("write-title").textContent = title;
  $("write-about").textContent = about;
  $("write-label").textContent = labelText;
  $("write-save").textContent = yes;
  $("write-save").classList.toggle("danger", danger);
  $("write-dialog").showModal();
  return new Promise((done) => {
    let text = "";
    $("write-form").onsubmit = (event) => { event.preventDefault(); text = $("write-text").value.trim(); $("write-dialog").close(); };
    $("write-dialog").addEventListener("close", () => done(text), { once: true });
  });
}

async function pause(paused) {
  const reason = paused ? await write("Pause the agent?", "It writes to nobody by itself until you let it go on. Customers who write are passed to a person. STOP still counts.", "Why", "Pause", true) : "";
  if (paused ? !reason : !await ask("Let the agent go on?", "It contacts customers again from the next minute.", "Go on")) return;
  const ready = busy($("pause"), "Saving...");
  try {
    showPaused((await api("/api/ops/automation", { paused, reason })).paused);
    toast(paused ? "The agent is paused." : "The agent works again.");
  } catch (error) { failed(error); }
  ready();
  refresh();
}

async function closeIncident(incident) {
  const finding = await write("Close this incident", "Somebody has to be able to read later what it was.", "What you found out, and what was done", "Close it");
  if (!finding) return;
  try {
    await api(`/api/ops/incidents/${incident.id}/close`, { finding });
    toast("Closed.");
  } catch (error) { failed(error); }
  refresh();
}

function drawPilot(pilot) {
  const { incidents } = pilot;
  showPaused(pilot.paused);
  $("pause").hidden = !may("admin");
  $("pause").disabled = !me.may_pause;
  $("pause").title = me.may_pause ? "" : "The public demo login may not pause the agent.";
  $("pause").textContent = pilot.paused ? "Let the agent go on" : "Pause the agent";
  $("pause").onclick = () => pause(!pilot.paused);
  const percent = (value) => value === null ? "–" : `${value}%`;
  const better = pilot.better_by === null ? "Not known yet" : `${pilot.better_by > 0 ? "+" : ""}${pilot.better_by} points`;
  draw($("pilot"), [pilot, me.role, me.may_pause], () => [
    el("dl", { class: "facts across" }, ...[["Brand", pilot.brand || "All of them"], ["Customers contacted", pilot.contacted], ["Most customers it may contact", pilot.most_customers ?? "No limit"],
      ["Delivered in the end", percent(pilot.delivered_percent)], ["Before the pilot", pilot.baseline_percent === null ? "Not entered" : percent(pilot.baseline_percent)], ["Difference", better],
      ["Typical time to delivery", pilot.median_hours_to_delivery === null ? "–" : `${pilot.median_hours_to_delivery} hours`], ["Handed to a person", percent(pilot.handed_to_desk_percent)],
      ["Cost per delivery", pilot.cost_per_delivered === null ? "–" : money(pilot.cost_per_delivered)], ["Wrong actions reported", pilot.wrong_actions], ["Complaints", pilot.complaints]]
      .flatMap(([name, value]) => [el("dt", { text: name }), el("dd", { text: value })])),
    el("p", { class: "soft small below", text: pilot.contacted && !pilot.known_results ? "The TMS sandbox has no real customers, so these figures say nothing about a real pilot yet." : "Only what the TMS reported counts as delivered. The pilot never grows by itself." }),
    incidents.latest.length && el("table", {}, el("thead", {}, el("tr", {}, ...["Incident", "Parcel", "Reported", "Found out", ""].map((text) => el("th", { scope: "col", text })))),
      el("tbody", {}, ...incidents.latest.map((i) => el("tr", {}, el("th", { scope: "row", class: "wraps", text: incidents.kinds[i.kind] }), el("td", {}, el("a", { href: `#${i.conversation_id}`, class: "code", text: i.awb })),
        el("td", { class: "soft", text: `${dayLabel(i.at)}, ${clock(i.at)}, by ${i.by}${i.note ? `: ${i.note}` : ""}` }), el("td", { class: "soft", text: i.closed_at ? `${i.finding} (${i.closed_by})` : i.stopped ? "Open. It paused the agent" : "Open" }),
        el("td", {}, !i.closed_at && me.may_pause && el("button", { text: "Close", "data-key": `close-${i.id}`, onclick: () => closeIncident(i) })))))),
  ]);
}

async function endSessions(name, button) {
  const mine = name === me.name;
  if (!await ask(mine ? "Sign out everywhere?" : `Sign ${name} out everywhere?`, mine ? "You are signed out here too, and on every other computer." : `${name} has to sign in again on every computer.`, "Sign out", true)) return;
  const ready = busy(button, "Ending...");
  try {
    await api("/api/ops/sign-out-everywhere", { name });
    if (mine) return signedOut("You are signed out everywhere.");
    toast(`${name} is signed out everywhere.`);
  } catch (error) { failed(error); }
  ready();
}

function drawTeam() {
  const named = me.people.filter((name) => name !== "shared login");
  draw($("team-table"), [me.people, me.workers, me.role, me.name, me.may_pause], () => named.length ? [el("table", {}, el("tbody", {}, ...named.map((name) => el("tr", {},
    el("th", { scope: "row", text: name === me.name ? `${name} (you)` : name }), el("td", { class: "soft", text: (me.workers || []).includes(name) ? "Works on cases" : "May only look" }),
    el("td", {}, (name === me.name || may("admin")) && el("div", { class: "row-buttons" }, el("button", { text: "Sign out everywhere", "data-key": `out-${name}`, "aria-label": `Sign ${name} out everywhere`, onclick: (event) => endSessions(name, event.currentTarget) })))))))]
    : [el("p", { class: "soft", text: "No names are set up: everybody uses the shared login." })]);
}
