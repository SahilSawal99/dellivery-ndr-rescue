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
        el("span", { id: "time-left" }),
        ours && doer("hand-back", "Hand back", "Handing back...", { title: "Let the agent continue", onclick: () => act("hand-back", "hand-back", {}, "The agent has the conversation again.") }),
        !madeUp && c.channel === "web" && !c.forgotten && may("agent") && el("button", { class: "plain", title: "The customer's link", "aria-label": "The customer's link", onclick: () => customerLink(c.id) }, icon("open")),
        el("button", { class: `plain info${ours ? " named" : ""}`, "aria-label": "Shipment details and actions", title: "Shipment details and actions", onclick: () => $("console").classList.toggle("show-side") }, icon("info"), ours && el("span", { text: "Actions" }))),
      el("div", { id: "messages", class: "messages", role: "log", "aria-label": "Messages", tabindex: "0" }),
      ours ? composer(c) : el("div", { class: "foot" }, el("div", { class: "owner" },
        el("span", { text: madeUp ? "A made-up customer, so nothing can be changed here. The agent's answers are real." : c.status === "opted_out" ? "This customer opted out. Nobody may message them again." : c.status === "needs_desk" ? `Needs a person${why ? `: ${why}` : ""}.` : c.status === "human" ? `${c.assigned_to || "A person"} has this conversation.` : c.status === "resolved" || c.status === "closed" ? "This case is finished." : "The agent is handling this conversation." }),
        madeUp && may("agent") && el("button", { text: "Try as a customer", onclick: () => $("new-test").click() }),
        !madeUp && may("agent") && c.status !== "opted_out" && !c.forgotten && doer("take-over", "Take over", "Taking over...", { class: "main", onclick: takeOver }))));
  }
  drawMessages($("messages"), c.messages.map((m) => ({ ...m, from: m.sender })), (m) => m.from !== "customer", (m) => [{ agent: "Agent", desk: "Desk" }[m.from], SENT[m.delivery]].filter(Boolean).join(", "));
  const minutes = minutesLate(c);
  $("time-left").replaceChildren(...(minutes === null ? [] : [caseTag(c)])); // how long they still wait in time, also while you read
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
  if ($("reply") && matchMedia("(min-width: 1000px) and (max-width: 1340px)").matches) $("console").classList.add("show-side"); // booking and returning are in there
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
  draw($("side"), [c.id, c.status, c.booked, c.done, c.timeline.length, c.pending_writes, c.changes, c.language, c.outcome, c.assigned_to, c.forgotten, c.priority, c.resolution, c.notes, c.story, me.role], () => {
    const mine = may("agent") && c.source !== "demo";
    const changes = c.changes.filter((change) => change.what !== "opt_out" || change.state !== "CONFIRMED");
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
    const picked = $("resolution")?.dataset.picked; // by a person. What we had proposed may be out of date by now
    const ended = picked || (c.done.includes("rto") ? "returned" : c.booked ? "booked" : "informed");
    const resolved = () => [el("h3", { text: "End the case" }), el("div", { class: "act ending" },
      el("select", { id: "resolution", "data-key": "resolution", "data-picked": picked || null, onchange: (event) => { event.currentTarget.dataset.picked = event.currentTarget.value; }, "aria-label": "How it ended" }, ...Object.entries(RESOLUTION).map(([value, text]) => el("option", { value, text, selected: value === ended ? "" : null }))),
      doer("resolve", "Mark resolved", "Saving...", { type: "button", onclick: () => act("resolve", "resolve", { resolution: $("resolution").value }, "Marked resolved.") }))];
    const note = $("note")?.value || "";
    const noting = running.get(c.id) === "note" ? "" : note;
    return [
      el("h3", { text: "In short" }),
      el("p", { class: "story", text: c.story.text }),
      el("p", { class: "next", text: c.story.next }),
      el("h3", { text: "Shipment" }),
      el("dl", { class: "facts" }, ...Object.entries(facts).filter(([, v]) => v).flatMap(([k, v]) => [el("dt", { text: k }), el("dd", { text: v })])),
      c.pending_writes.length && el("p", { class: "notice", text: "Waiting for the TMS to confirm a change. It is retried automatically. You can book again once it is confirmed." }),
      changes.length && el("h3", { text: "Changes in the TMS" }),
      changes.length && el("ol", { class: "changes" }, ...changes.map((change) => el("li", {},
        el("span", { class: `slip ${change.state.toLowerCase()}`, text: CHANGE[change.state] }), el("strong", { text: label(WRITE, change.what) }),
        el("div", { class: "small soft", text: [change.wish && detail(change.wish), `asked ${dayLabel(change.asked_at).toLowerCase()} ${clock(change.asked_at)}`, change.tries > 1 && `${change.tries} tries`, change.problem].filter(Boolean).join(", ") }),
        el("div", { class: "small soft code", title: "The same key goes with every try, so the TMS can never do this twice", text: change.key })))),
      c.booked && c.outcome === "booked" && el("p", { class: "soft small", text: "Booked is not delivered: we ask the TMS from the booked day on." }),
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
      may("agent") && c.source !== "demo" && el("button", { "data-key": "incident", text: "Something went wrong", title: "Report a wrong booking, a wrong message or a complaint", onclick: () => reportIncident(c) }),
      el("h3", { text: "Timeline" }),
      el("ol", { class: "route" }, ...c.timeline.map((e) => el("li", { class: mood(e.event) }, document.createTextNode(label(EVENT, e.event)),
        el("div", { class: "small soft", text: [`${dayLabel(e.at)} ${clock(e.at)}`, detail(e.detail), SAID[e.source], e.said_at && `it happened ${dayLabel(e.said_at).toLowerCase()} ${clock(e.said_at)}`].filter(Boolean).join(", ") })))),
      me.may_delete && c.source !== "demo" && !c.forgotten && doer("delete", "Delete personal data", "Deleting...", { class: "danger", onclick: async () => {
        if (await ask("Delete this customer's data?", "Their messages, name, address and number are deleted for good, in all their chats, and their links end. The figures and an opt-out stay.", "Delete", true)) act("delete", "delete-personal-data", {}, "Deleted.");
      } }),
    ];
  });
}

// The kinds come from the server. A serious one in the pilot stops the agent for everybody, so the dialog says so first.
async function reportIncident(c) {
  $("incident-form").reset();
  $("incident-error").textContent = "";
  $("incident-kind").replaceChildren();
  $("incident-about").textContent = c.source === "pilot" ? "Anything but a complaint pauses the agent for every customer, until an admin has looked into it." : "A test conversation: it is written down, and nothing is stopped.";
  $("incident-dialog").showModal();
  $("incident-form").onsubmit = async (event) => {
    event.preventDefault();
    const ready = busy($("incident-save"), "Reporting...");
    try {
      const talk = await api(`/api/ops/conversations/${c.id}/incident`, { kind: $("incident-kind").value, note: $("incident-note").value });
      $("incident-dialog").close();
      toast(talk.paused ? "Reported. The agent is paused." : "Reported.");
      if (view.id === c.id) drawTalk(talk);
      know(await api("/api/ops/me"));
    } catch (error) { if (error.status === 401) { $("incident-dialog").close(); failed(error); } else $("incident-error").textContent = error.message; }
    ready();
  };
  try {
    const { incidents } = await api("/api/ops/pilot");
    $("incident-kind").replaceChildren(...Object.entries(incidents.kinds).map(([value, text]) => el("option", { value, text })));
  } catch (error) { $("incident-error").textContent = error.message; }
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
