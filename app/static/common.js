// Shared by both pages. Text is always set as text, never as HTML, so nothing
// a customer types can run as code in the desk's browser.
const $ = (id) => document.getElementById(id);

function el(tag, options = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(options)) {
    if (name === "class") node.className = value;
    else if (name === "text") node.textContent = value;
    else if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (value !== undefined && value !== null) node.setAttribute(name, value);
  }
  node.append(...children.filter(Boolean));
  return node;
}

const ICONS = {
  back: "M15 5l-7 7 7 7", info: "M12 11v5M12 7.800v.100M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z",
  send: "M5 12h14M13 6l6 6-6 6", close: "M6 6l12 12M18 6L6 18", open: "M14 5h5v5M19 5l-8 8M17 14v4a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1h4",
};
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

// Every answer from the server comes through here. No answer at all sets `offline`:
// then nobody knows yet whether the server did it, and the page must not guess.
async function api(path, body, headers = {}) {
  const signal = AbortSignal.timeout?.(body === undefined ? 20e3 : 120e3); // a slow TMS may take over a minute
  const response = await fetch(path, body === undefined ? { signal, headers } : {
    method: "POST", headers: { ...headers, "Content-Type": "application/json" }, body: JSON.stringify(body), signal,
  }).catch(() => { throw Object.assign(new Error("No connection. Please try again."), { offline: true }); });
  const data = await response.json().catch(() => response.ok && response.status !== 204 ? null : {});
  if (data === null) throw Object.assign(new Error("The answer could not be read. Please try again."), { offline: true });
  if (!response.ok) {
    const error = new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.");
    error.status = response.status;
    error.confirm = data.confirm;
    error.owner = data.owner;
    error.code = data.code;
    throw error;
  }
  return data;
}

// While the server works, the button says so and cannot be pressed twice. Returns the way back.
function busy(button, text) {
  const before = button.textContent;
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  button.textContent = text;
  return () => {
    button.disabled = false;
    button.removeAttribute("aria-busy");
    button.textContent = before;
  };
}

// -- times ----------------------------------------------------------------------

const locale = () => `${document.documentElement.lang || "en"}-IN`;
const rupees = (amount) => `₹${Number(amount).toLocaleString("en-IN")}`;
const clock = (iso) => new Date(iso).toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit" });
const dayOf = (iso) => new Date(iso).toLocaleDateString(locale(), { day: "numeric", month: "short" });

function dayLabel(iso) {
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(iso).setHours(0, 0, 0, 0)) / 864e5);
  if (days > 1) return dayOf(iso);
  const name = new Intl.RelativeTimeFormat(locale(), { numeric: "auto" }).format(-days, "day"); // "today", in their language
  return name[0].toUpperCase() + name.slice(1);
}

function ago(iso) {
  const minutes = Math.floor((Date.now() - new Date(iso)) / 6e4);
  if (minutes < 1) return "now";
  if (minutes < 60) return `${minutes} min`;
  return minutes < 24 * 60 ? `${Math.floor(minutes / 60)} h` : dayOf(iso);
}

// -- messages ---------------------------------------------------------------------

// Our own messages may hold a payment link, so make it one. Customers' text stays plain.
function withLinks(text) {
  return text.split(/(https:\/\/[^\s]+)/).map((part, n) => n % 2
    ? el("a", { href: part, target: "_blank", rel: "noopener noreferrer", text: part }) : document.createTextNode(part));
}

// `mine` says whose messages sit on the right. Redraws only when something is new.
function drawMessages(box, messages, mine, note) {
  const version = `${messages.length} ${messages.at(-1)?.id} ${messages.map((m) => m.delivery || "").join()}`;
  if (box.dataset.version === version) return;
  const first = !box.dataset.version;
  const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
  box.dataset.version = version;
  const known = first ? Infinity : Number(box.dataset.newest) || 0; // only what arrives while you watch moves
  box.dataset.newest = messages.at(-1)?.id || 0;
  const nodes = [];
  messages.forEach((m, n) => {
    const before = messages[n - 1];
    if (!before || dayLabel(before.at) !== dayLabel(m.at)) nodes.push(el("div", { class: "day", text: dayLabel(m.at) }));
    const kind = ["bubble", mine(m) && "right", m.from === "desk" && "person", before?.from === m.from && "same", m.id > known && !mine(m) && "new"].filter(Boolean).join(" ");
    nodes.push(el("div", { class: kind }, ...(m.from === "customer" ? [document.createTextNode(m.text)] : withLinks(m.text)),
      el("small", { text: [note?.(m), clock(m.at)].filter(Boolean).join(", ") })));
  });
  box.replaceChildren(...nodes);
  if (first || atEnd) box.scrollTop = box.scrollHeight;
}

const typing = () => el("div", { class: "bubble typing", role: "status", "aria-label": "Replying" }, el("i"), el("i"), el("i"));

// Enter sends, Shift+Enter makes a new line.
function sendOnEnter(textarea) {
  textarea.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      textarea.form.requestSubmit();
    }
  });
}

function repeat(seconds, job) {
  setInterval(() => { if (!document.hidden) job(); }, seconds * 1000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) job(); });
}
