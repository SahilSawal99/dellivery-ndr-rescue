// The pilot day by day, what has to be there before it can start, and who agreed to be written to.

const DAY_COLUMNS = { new: "New", contacted: "Contacted", replied: "Replied", booked: "Booked", delivered: "Delivered", failed_again: "Failed again", returned: "Returned", to_a_person: "To a person", stopped: "STOP", incidents: "Incidents" };

function drawPilotDays({ days }) {
  const share = (value) => value === null ? "–" : `${value}%`;
  draw($("day-table"), days, () => [el("table", {}, el("thead", {}, el("tr", {}, ...["Day", ...Object.values(DAY_COLUMNS), "TMS calls failed", "WhatsApp calls failed"].map((text) => el("th", { scope: "col", text })))),
    el("tbody", {}, ...days.map((day) => el("tr", {}, el("th", { scope: "row", class: "nowrap", text: dayLabel(`${day.day}T12:00:00+05:30`) }),
      ...Object.keys(DAY_COLUMNS).map((name) => el("td", { class: day[name] ? "" : "soft", text: day[name] })),
      el("td", { class: "soft", text: share(day.tms_failed_percent) }), el("td", { class: "soft", text: share(day.whatsapp_failed_percent) })))))]);
}

function drawNeeds(needs) {
  const missing = needs.filter((need) => !need.done).length;
  $("needs-title").textContent = missing ? `Before a real pilot can start: ${missing} of ${needs.length} missing` : "Everything the settings can show is there";
  draw($("needs"), needs, () => needs.map(({ what, done }) => el("li", { class: done ? "good" : "" }, el("span", { "aria-hidden": "true", text: done ? "✓" : "○" }), el("span", { text: what }), el("span", { class: "soft", text: done ? "done" : "missing" }))));
}

function drawConsents({ required, recorded }) {
  $("consent-count").textContent = `${recorded} ${recorded === 1 ? "person has" : "people have"} agreed, as far as we were told. ${required ? "Nobody else gets a WhatsApp message." : "This server does not check it."}`;
  $("consent-open").hidden = !may("admin");
  $("consent-open").disabled = !me.may_pause;
  $("consent-open").title = me.may_pause ? "" : "The public demo login may not record a consent.";
}

const numbersTyped = () => $("consent-numbers").value.split(/[\n,;]+/).map((number) => number.trim()).filter(Boolean);

$("consent-open").addEventListener("click", () => {
  $("consent-form").reset();
  $("consent-error").textContent = "";
  $("consent-day").max = new Date(Date.now() + 330 * 6e4).toISOString().slice(0, 10); // today in India
  $("consent-dialog").showModal();
});
$("consent-cancel").addEventListener("click", () => $("consent-dialog").close());
$("consent-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const ready = busy($("consent-save"), "Saving...");
  try {
    const done = await api("/api/ops/consents", { numbers: numbersTyped(), source: $("consent-source").value, agreed_on: $("consent-day").value });
    $("consent-dialog").close();
    toast([`${done.recorded} recorded.`, done.stopped && `${done.stopped} said STOP before, so they stay left alone.`, done.unreadable && `${done.unreadable} could not be read as an Indian mobile number.`].filter(Boolean).join(" "));
    refresh();
  } catch (error) { $("consent-error").textContent = error.message; }
  ready();
});
