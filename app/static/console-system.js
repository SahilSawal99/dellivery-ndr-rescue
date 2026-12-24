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
