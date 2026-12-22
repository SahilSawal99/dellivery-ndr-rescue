const url = `/api/chat/${encodeURIComponent(location.pathname.split("/").pop())}`;
const box = $("messages");
let sending = false;

// The texts around the chat, in the customer's language.
const WORDS = {
  en: { message: "Message", person: "You are chatting with a person from the delivery desk.", stopped: "You opted out. We will not message you again.",
    slow: "Checking with our delivery system. This can take a few seconds.", unsure: "We could not tell if that was received. Checking...", offline: "No connection. Trying again...", fast: "Too many messages at once. Please wait a minute." },
  hi: { message: "संदेश लिखें", person: "अब आप डिलीवरी डेस्क के एक व्यक्ति से बात कर रहे हैं।", stopped: "आपने संदेश बंद कर दिए हैं। हम आपको दोबारा संदेश नहीं भेजेंगे।",
    slow: "हम अपने डिलीवरी सिस्टम में देख रहे हैं। कुछ सेकंड लग सकते हैं।", unsure: "पता नहीं चला कि आपका संदेश मिला या नहीं। देख रहे हैं...", offline: "इंटरनेट कनेक्शन नहीं है। फिर कोशिश कर रहे हैं...", fast: "एक साथ बहुत सारे संदेश आ गए। कृपया एक मिनट रुकें।" },
  ta: { message: "செய்தி எழுதுங்கள்", person: "இப்போது டெலிவரி டெஸ்கில் உள்ள ஒருவருடன் பேசுகிறீர்கள்.", stopped: "நீங்கள் செய்திகளை நிறுத்திவிட்டீர்கள். இனி உங்களுக்கு செய்தி அனுப்ப மாட்டோம்.",
    slow: "எங்கள் டெலிவரி சிஸ்டத்தில் பார்க்கிறோம். சில வினாடிகள் ஆகலாம்.", unsure: "உங்கள் செய்தி கிடைத்ததா என்று தெரியவில்லை. பார்க்கிறோம்...", offline: "இணைய இணைப்பு இல்லை. மீண்டும் முயற்சிக்கிறோம்...", fast: "ஒரே நேரத்தில் பல செய்திகள் வந்துள்ளன. ஒரு நிமிடம் காத்திருக்கவும்." },
};
const say = (key) => WORDS[document.documentElement.lang][key];

function notice(text) {
  $("notice").textContent = text;
  $("notice").hidden = !text;
}

function show(chat) {
  document.documentElement.lang = { hi: "hi", ta: "ta" }[chat.language] || "en";
  $("about").textContent = `${chat.brand}: ${chat.item}, ${rupees(chat.amount)}`;
  $("text").placeholder = say("message");
  drawMessages(box, chat.messages, (m) => m.from === "customer", (m) => m.from === "desk" && "Delivery desk");
  $("composer").hidden = chat.closed;
  const answers = JSON.stringify(chat.suggestions);
  if ($("answers").dataset.version !== answers) {
    $("answers").dataset.version = answers;
    $("answers").replaceChildren(...chat.suggestions.map((text) => el("button", { type: "button", text, onclick: () => send(text) })));
    if (chat.suggestions.length) box.scrollTop = box.scrollHeight;
  }
  $("answers").hidden = !chat.suggestions.length;
  notice(chat.closed ? say("stopped")
    : chat.with_person ? say("person") : "");
}

async function refresh() {
  if (sending) return;
  try {
    const chat = await api(url);
    if (!sending) show(chat);
  } catch (error) {
    if (error.status === 404) {
      $("composer").hidden = true;
      notice("This chat link is not valid. Please open the link from your message again.");
    } else notice(say("offline"));
  }
}

async function send(text) {
  if (!text || sending) return;
  sending = true;
  $("answers").hidden = true;
  notice("");
  const waiting = typing();
  box.append(el("div", { class: "bubble right sending", text }), waiting);
  box.scrollTop = box.scrollHeight;
  const slow = setTimeout(() => notice(say("slow")), 4000);
  try {
    show(await api(`${url}/messages`, { text }));
  } catch (error) {
    waiting.remove();
    box.dataset.version = "stale"; // the next refresh shows what really arrived
    notice(say(error.status === 429 ? "fast" : "unsure"));
    if (error.status === 429) $("text").value = text; // it was not received, so give it back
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
refresh();
repeat(3, refresh);
