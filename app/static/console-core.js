// What every page of the console needs: who is signed in, what is shown, loading and drawing.
const PAGE = 100;
const view = { limit: PAGE, skip: 0, page: "", split: "reason", source: "pilot", status: "", id: undefined, frame: "", choosing: false, scale: "count", picks: {}, cases: 20 };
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

const ENDED = "Your session has ended. Sign in again, and you are back where you were.";

function failed(error) {
  if (error.status === 401) signedOut(ENDED);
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

async function signedOut(why = "") {
  kept.clear();
  forgetPage();
  $("splash").hidden = $("console").hidden = true;
  $("gate").hidden = false;
  $("code").hidden = $("code-label").hidden = true;
  $("code").value = "";
  $("password").focus();
  if (why) $("sign-in-error").textContent = why;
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
  showPaused(who.paused);
}

// Everybody has to see at once that the agent writes to nobody.
function showPaused(paused) {
  $("paused").hidden = !paused;
  if (paused) $("paused").textContent = `The agent is paused since ${dayLabel(paused.at).toLowerCase()} ${clock(paused.at)}: ${paused.reason} (${paused.by}). It writes to nobody. Customers who write are passed to a person.`;
}

// Nothing of the last person stays on the page for the next one.
function forgetPage() {
  me = { role: "viewer", people: [], may_delete: false };
  Object.assign(view, { source: "pilot", status: "", chosen: false, choosing: false, picks: {}, cases: 20 });
  clearFilters();
  chosenMany.clear();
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
  if (view.page === "dashboard") {
    const { source } = view, chosen = chosenDays();
    const query = new URLSearchParams({ source, ...chosen, limit: view.cases });
    Object.entries(view.picks).forEach(([by, value]) => query.append("pick", `${by}:${value}`));
    const [dashboard, cases] = await Promise.all([api(`/api/ops/dashboard?${new URLSearchParams({ source, ...chosen })}`), api(`/api/ops/cases?${query}`)]);
    return () => { kept.set("dashboard", { source, chosen, dashboard }); drawDashboard(dashboard); drawCases(cases); };
  }
  if (view.page === "brands") {
    const brands = await api("/api/ops/brands");
    return () => { kept.set("brands", brands); drawBrands(brands); };
  }
  if (view.page === "system") {
    const [system, audit, givenUp, pilot, days, consents] = await Promise.all([api("/api/ops/system"), may("admin") && api("/api/ops/audit"), api("/api/ops/given-up"), api("/api/ops/pilot"), api("/api/ops/daily"), api("/api/ops/consents")]);
    return () => { drawSystem(system, audit); drawGivenUp(givenUp); drawPilot(pilot); drawNeeds(pilot.needs); drawPilotDays(days); drawConsents(consents); drawTeam(); };
  }
  const query = new URLSearchParams({ source: view.source, status: view.status, search: await searchWords(), limit: view.limit, skip: view.skip });
  FILTERS.forEach((f) => query.set(f, $(f).value));
  const [list, m, talk] = await Promise.all([api(`/api/ops/conversations?${query}`), api(`/api/ops/metrics?source=${view.source}`),
    view.id && api(`/api/ops/conversations/${view.id}`).catch((error) => { if (error.status !== 404) throw error; return "gone"; })]);
  return () => {
    drawWaiting(m.status.needs_desk);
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
  if (lost?.status === 401) return signedOut(ENDED);
  online(lost);
}

// The last picture of this page, until the new one is here.
function showKept() {
  const dashboard = view.page === "dashboard" && kept.get("dashboard");
  if (dashboard && dashboard.source === view.source && JSON.stringify(dashboard.chosen) === JSON.stringify(chosenDays())) drawDashboard(dashboard.dashboard);
  const brands = view.page === "brands" && kept.get("brands");
  if (brands) drawBrands(brands);
}

function reload() { // what is on screen no longer matches the choice, so it fades until the answer is here
  view.limit = PAGE;
  view.skip = 0;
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
  $("live").classList.toggle("not", Boolean(error));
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
