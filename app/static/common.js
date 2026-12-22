// Shared by both pages. Text is always set with textContent, never as HTML, so
// nothing a customer types can run as code in the desk's browser.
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

async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.");
    error.status = response.status;
    error.confirm = data.confirm;
    throw error;
  }
  return data;
}

const clock = (iso) => new Date(iso).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });

// Redraw the messages only when there is something new, and keep the reader's place.
function drawMessages(box, bubbles, version) {
  if (box.dataset.version === version) return;
  const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 60 || !box.dataset.version;
  box.dataset.version = version;
  box.replaceChildren(...bubbles);
  if (atEnd) box.scrollTop = box.scrollHeight;
}

function repeat(seconds, job) {
  setInterval(() => { if (!document.hidden) job(); }, seconds * 1000);
}
