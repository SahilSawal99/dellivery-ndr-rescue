// The buttons and fields that are always there, and the start. Loaded last: console.html names the other parts.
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
    await api("/api/ops/sign-in", { name: $("name").value, password: $("password").value, code: $("code").value });
    $("password").value = $("code").value = "";
    signedIn(await api("/api/ops/me"));
  } catch (error) {
    $("sign-in-error").textContent = error.message;
    if (error.code) $("code").hidden = $("code-label").hidden = false; // the password was right, and this login needs a second proof
    $(error.code ? "code" : "password").select();
  }
  ready();
});
$("sign-out").addEventListener("click", () => api("/api/ops/sign-out", {}).then(() => signedOut(), failed));
function choose(kind, value) { // the pressed button in a group
  view[kind] = value;
  document.querySelectorAll(`[data-${kind}]`).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset[kind] === value)));
}
function chooseSource(source) {
  view.chosen = true;
  choose("source", source);
  view.choosing = false;
  chosenMany.clear();
  kept.set("source", source);
  view.status = "";
  view.limit = PAGE;
  view.skip = 0;
  view.picks = {};
  $("console").classList.add("loading");
  if (view.id) location.hash = "conversations"; else refresh();
}
document.querySelectorAll("[data-source]").forEach((button) => button.addEventListener("click", () => chooseSource(button.dataset.source)));
document.querySelectorAll("[data-split]").forEach((button) => button.addEventListener("click", () => { choose("split", button.dataset.split); if (drawMatrix.groups) drawMatrix(drawMatrix.groups, drawMatrix.stages); }));
document.querySelectorAll("[data-scale]").forEach((button) => button.addEventListener("click", () => { choose("scale", button.dataset.scale); if (drawCharts.last) drawCharts(drawCharts.last); }));
FILTERS.forEach((f) => $(f).addEventListener("change", () => { markFilters(); reload(); }));
$("clear").addEventListener("click", () => { clearFilters(); reload(); $("search").focus(); });
$("choose-many").addEventListener("click", () => chooseMany(!view.choosing));
$("many").addEventListener("submit", giveMany);
["day-brand", "day-range", "since", "until"].forEach((id) => $(id).addEventListener("change", () => { $("own-days").hidden = $("day-range").value !== "own"; reload(); }));
$("days").addEventListener("submit", (event) => event.preventDefault());
$("incident-cancel").addEventListener("click", () => $("incident-dialog").close());
$("write-cancel").addEventListener("click", () => $("write-dialog").close());
$("search").addEventListener("input", () => { markFilters(); clearTimeout(refresh.typing); refresh.typing = setTimeout(reload, 250); });
$("list").addEventListener("keydown", (event) => { // arrow keys walk the list, so Tab needs only one step to pass it
  const next = { ArrowDown: "nextElementSibling", ArrowUp: "previousElementSibling" }[event.key];
  const rows = $("list").querySelectorAll(".row");
  const row = event.key === "Home" ? rows[0] : event.key === "End" ? rows[rows.length - 1] : next && document.activeElement[next];
  if (row?.matches(".row") && document.activeElement.matches(".row")) { event.preventDefault(); row.focus(); }
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || !$("console").classList.contains("show-side") || document.querySelector("dialog[open]")) return;
  $("console").classList.remove("show-side");
  document.querySelector(".info")?.focus();
});
["since", "until"].forEach((id) => $(id).addEventListener("change", () => { $("until").min = $("since").value; $("since").max = $("until").value; }));
document.addEventListener("click", (event) => { // on a narrow screen, a click outside closes the details
  if (innerWidth < 1000 && $("console").classList.contains("show-side") && !event.target.closest(".side, .info, dialog")) $("console").classList.remove("show-side");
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
    clearFilters();
    location.hash = id;
  } catch (error) { $("test-error").textContent = error.message; }
  clearTimeout(slow);
  $("test-slow").hidden = true;
  ready();
});

fill($("reason"), "All reasons", REASON);
fill($("language"), "All languages", LANGUAGE);
fill($("only"), "All cases", ONLY);
fill($("outcome"), "Any parcel state", OUTCOME);
fill($("day-range"), "All days", DAYS);
fill($("test-brand"), "Any brand", {});
$("test-reason").replaceChildren(...Object.entries(REASON).map(([value, text]) => el("option", { value, text })));
$("toast").addEventListener("click", () => { $("toast").hidden = true; });
start();
repeat(4, () => refresh(true));
