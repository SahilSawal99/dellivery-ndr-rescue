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

$("brand-cancel").addEventListener("click", closeBrand);
$("brand-dialog").addEventListener("cancel", (event) => { event.preventDefault(); closeBrand(); }); // Escape
$("brand-dialog").addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") { event.preventDefault(); if (may("admin")) $("brand-form").requestSubmit(); }
});
