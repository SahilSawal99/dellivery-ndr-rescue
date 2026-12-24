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
