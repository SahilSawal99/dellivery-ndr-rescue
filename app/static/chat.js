// The key stands behind the # of the link, which browsers never send. So it goes to our server in a header, and to nobody else.
const key = { "X-Chat-Key": location.hash.slice(1).replace(/[^\w-]/g, "") };
let ended = false; // the link opens nothing any more, so stop asking
window.addEventListener("hashchange", () => location.reload()); // another link was opened in this tab
const box = $("messages");
let sending = false;
let sent = 0; // counts messages, to drop an older answer that arrives late
let newest = 0; // the last message we have seen
let unsure = null; // a message we got no answer for
let problem = ""; // what to tell the customer until they write again

// The texts around the chat, in the customer's language.
const WORDS = {
  en: { booked: "Your delivery is booked", message: "Message", received: "Received", human: "Talk to a person", asks: "I want to talk to a person", person: "You are chatting with a person from the delivery desk.", stopped: "You opted out. We will not message you again.",
    slow: "Checking with our delivery system. This can take a few seconds.", unsure: "We could not tell if that was received. Checking...", lost: "Your last message did not reach us. Please send it again.", offline: "No connection. Trying again...", fast: "Too many messages at once. Please wait a minute." },
  hi: { booked: "आपकी डिलीवरी बुक है", message: "संदेश लिखें", received: "मिल गया", human: "किसी व्यक्ति से बात करें", asks: "मुझे किसी व्यक्ति से बात करनी है", person: "अब आप डिलीवरी डेस्क के एक व्यक्ति से बात कर रहे हैं।", stopped: "आपने संदेश बंद कर दिए हैं। हम आपको दोबारा संदेश नहीं भेजेंगे।",
    slow: "हम अपने डिलीवरी सिस्टम में देख रहे हैं। कुछ सेकंड लग सकते हैं।", unsure: "पता नहीं चला कि आपका संदेश मिला या नहीं। देख रहे हैं...", lost: "आपका पिछला संदेश हम तक नहीं पहुँचा। कृपया उसे दोबारा भेजें।", offline: "इंटरनेट कनेक्शन नहीं है। फिर कोशिश कर रहे हैं...", fast: "एक साथ बहुत सारे संदेश आ गए। कृपया एक मिनट रुकें।" },
  ta: { booked: "உங்கள் டெலிவரி பதிவாகியுள்ளது", message: "செய்தி எழுதுங்கள்", received: "கிடைத்தது", human: "ஒருவருடன் பேச", asks: "மனிதரிடம் பேச வேண்டும்", person: "இப்போது டெலிவரி டெஸ்கில் உள்ள ஒருவருடன் பேசுகிறீர்கள்.", stopped: "நீங்கள் செய்திகளை நிறுத்திவிட்டீர்கள். இனி உங்களுக்கு செய்தி அனுப்ப மாட்டோம்.",
    slow: "எங்கள் டெலிவரி சிஸ்டத்தில் பார்க்கிறோம். சில வினாடிகள் ஆகலாம்.", unsure: "உங்கள் செய்தி கிடைத்ததா என்று தெரியவில்லை. பார்க்கிறோம்...", lost: "உங்கள் கடைசி செய்தி எங்களுக்கு வரவில்லை. மீண்டும் அனுப்பவும்.", offline: "இணைய இணைப்பு இல்லை. மீண்டும் முயற்சிக்கிறோம்...", fast: "ஒரே நேரத்தில் பல செய்திகள் வந்துள்ளன. ஒரு நிமிடம் காத்திருக்கவும்." },
};
const say = (key) => WORDS[document.documentElement.lang][key];

function notice(text) {
  $("notice").textContent = text;
  $("notice").hidden = !text;
}

// We got no answer for a message. Now the server says what it has: if ours is missing, give the text back.
function settle(chat) {
  const arrived = chat.messages.some((m) => m.from === "customer" && m.id > unsure.after && m.text === unsure.text);
  problem = arrived ? "" : "lost";
  if (!arrived && !$("text").value) $("text").value = unsure.text;
  unsure = null;
}

// The ticket stands above the chat while the courier's system holds a booking. The server says so, never this page.
function drawTicket(booked) {
  const version = booked ? `${booked.when} ${document.documentElement.lang}` : "";
  if (($("ticket").dataset.version || "") === version) return;
  $("ticket").dataset.version = version;
  $("ticket").hidden = !booked;
  if (!booked) return $("ticket").replaceChildren();
  const day = new Date(`${booked.date}T00:00`);
  $("ticket").replaceChildren(el("div", { class: "pass" },
    el("div", { class: "stub", "aria-hidden": "true" }, el("b", { text: day.getDate() }), el("span", { text: day.toLocaleDateString(locale(), { month: "short" }) })),
    el("div", {}, el("strong", { text: say("booked") }), el("p", { text: booked.when })),
    el("div", { class: "cube", "aria-hidden": "true" }, ...Array.from({ length: 6 }, () => el("i")))));
}

function show(chat) {
  if (unsure) settle(chat);
  newest = chat.messages.at(-1)?.id || 0;
  document.documentElement.lang = { hi: "hi", ta: "ta" }[chat.language] || "en";
  $("about").textContent = `${chat.brand}: ${chat.item}, ${rupees(chat.amount)}`;
  $("text").placeholder = say("message");
  drawTicket(chat.booked);
  const last = chat.messages.findLast((m) => m.from === "customer")?.id; // it comes from the server, so it has arrived
  drawMessages(box, chat.messages, (m) => m.from === "customer", (m) => m.from === "desk" ? "Delivery desk" : m.id === last && say("received"));
  $("human").textContent = say("human");
  $("human").hidden = chat.closed || chat.with_person || chat.asked_for_person;
  $("composer").hidden = chat.closed;
  const answers = JSON.stringify(chat.suggestions);
  if ($("answers").dataset.version !== answers) {
    $("answers").dataset.version = answers;
    $("answers").replaceChildren(...chat.suggestions.map((text) => el("button", { type: "button", text, onclick: () => send(text) })));
  }
  $("answers").hidden = !chat.suggestions.length;
  notice(chat.closed ? say("stopped")
    : problem ? say(problem) : chat.with_person ? say("person") : "");
}

async function refresh() {
  if (sending || ended || refresh.running) return;
  refresh.running = true;
  const before = sent;
  try {
    const chat = await api("/api/chat", undefined, key);
    if (before === sent) show(chat);
  } catch (error) {
    if (error.status === 404 || error.status === 410 || error.status === 429) end(error.status);
    else if (before === sent) notice(say("offline"));
  }
  refresh.running = false;
}

function end(status) {
  ended = true;
  $("composer").hidden = $("answers").hidden = $("human").hidden = true;
  box.replaceChildren(el("div", { class: "nothing" }, el("strong", { text: status === 410 ? "This chat has ended" : "This chat cannot be opened" })));
  drawTicket(null);
  $("about").textContent = "Your delivery";
  notice(status === 410 ? "This link has ended. Please ask us for a new one."
    : status === 429 ? "Too many wrong links from here. Please try again in 5 minutes." : "This chat link is not valid. Please open the link from your message again.");
}

async function send(text) {
  if (!text || sending || ended) return;
  sending = true;
  sent += 1;
  unsure = null;
  problem = "";
  $("answers").hidden = true;
  notice("");
  const waiting = typing();
  box.append(el("div", { class: "bubble right sending", text }), waiting);
  box.scrollTop = box.scrollHeight;
  const slow = setTimeout(() => notice(say("slow")), 4000);
  try {
    show(await api("/api/chat/messages", { text }, key));
  } catch (error) {
    waiting.remove();
    box.dataset.version = "stale"; // the next refresh shows what really arrived
    if (error.status === 404 || error.status === 410) {
      clearTimeout(slow);
      sending = false;
      return end(error.status);
    }
    if (error.status === 429) { // it was not received, so give it back
      problem = "fast";
      $("text").value = text;
    } else unsure = { text, after: newest };
    notice(say(problem || "unsure"));
  }
  clearTimeout(slow);
  sending = false;
}

$("composer").addEventListener("submit", (event) => {
  event.preventDefault();
  if (sending) return;
  const text = $("text").value.trim();
  $("text").value = "";
  $("text").focus();
  send(text);
});
sendOnEnter($("text"));
$("human").addEventListener("click", () => send(say("asks")));

// The answers, a notice or the phone's keyboard take room from the messages. Keep the newest one in sight.
let atEnd = true, height = box.clientHeight;
box.addEventListener("scroll", () => {
  // If the box has just become smaller, this is not the customer scrolling up.
  if (box.clientHeight === height) atEnd = box.scrollHeight - box.scrollTop - height < 80;
});
new ResizeObserver(() => {
  height = box.clientHeight;
  if (atEnd) box.scrollTop = box.scrollHeight;
}).observe(box);

box.append(typing()); // until the first answer
refresh();
repeat(3, refresh);
