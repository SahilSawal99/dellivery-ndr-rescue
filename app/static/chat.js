const id = location.pathname.split("/").pop();
const url = `/api/chat/${encodeURIComponent(id)}`;
let sending = false;

function notice(text) {
  $("notice").textContent = text;
  $("notice").hidden = !text;
}

function show(chat) {
  $("about").textContent = `Your ${chat.brand} order: ${chat.item}`;
  drawMessages($("messages"), chat.messages.map((m) =>
    el("div", { class: `bubble ${m.mine ? "right" : ""}` }, document.createTextNode(m.text), el("small", { text: clock(m.at) }))),
    String(chat.messages.length));
  $("composer").hidden = chat.closed;
  notice(chat.closed ? "You opted out. We will not send you any more messages." : "");
}

async function refresh() {
  if (sending) return;
  try {
    const chat = await api(url);
    if (!sending) show(chat);
  } catch (error) {
    notice(error.status === 404 ? "This chat link is not valid." : "Connection lost. Trying again...");
    if (error.status === 404) $("composer").hidden = true;
  }
}

$("composer").addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = $("text").value.trim();
  if (!text || sending) return;
  sending = true;
  $("text").value = "";
  $("messages").append(el("div", { class: "bubble right", text }));
  $("messages").scrollTop = $("messages").scrollHeight;
  const slow = setTimeout(() => notice("Checking with our delivery system..."), 1500);
  try {
    const chat = await api(`${url}/messages`, { text });
    clearTimeout(slow);
    show(chat);
  } catch {
    clearTimeout(slow);
    notice("We could not tell if that was received. The chat will update in a moment.");
  }
  sending = false;
  $("text").focus();
});

refresh();
repeat(3, refresh);
