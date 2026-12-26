// The front page: scrolling moves the 3D scene along, and a visitor can answer the real agent as the customer.
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const version = new URL(document.currentScript.src).search; // so that a new version of the scene has a new address
const steps = [...document.querySelectorAll("[data-step]")];
const NAMES = { en: "English", hinglish: "Hinglish", hi: "Hindi", ta: "Tamil" };
const WISH = { stop: "No more messages", person: "Wants a person", return: "Send it back", online: "Pay online", address: "Another address" };
const TODAY = new Date().toLocaleDateString("en-GB", { weekday: "long", timeZone: "Asia/Kolkata" }); // the agent's day is the day in India
const SUNDAY_IS_NEXT = TODAY === "Saturday"; // nobody delivers on a Sunday, so the examples ask for Monday then
const FIRST = [SUNDAY_IS_NEXT ? "parso shaam ko bhej do" : "kal shaam ko bhej do", "I never ordered this", "STOP"];
let scene = null;
let texts = [], talk = []; // what the visitor wrote, and the whole conversation
let drawn = [], dots = null; // what of it stands on the page
let over = false; // it has come to its end, so the next message begins a new one
let sending = false, typedBy = 0;
let trying = false; // the scene shows the visitor's own conversation

// -- the scene --------------------------------------------------------------------

const place = () => {
  const y = scrollY + innerHeight * 0.35;
  const n = steps.findLastIndex((step) => step.offsetTop <= y);
  if (n < 0) return 0;
  const end = steps[n + 1]?.offsetTop ?? steps[n].offsetTop + steps[n].offsetHeight;
  return Math.min(4, n + Math.max(0, (y - steps[n].offsetTop) / (end - steps[n].offsetTop) - 0.45) / 0.55);
};

function follow() {
  scene?.go(place());
  scene?.cover(scrollY > document.querySelector(".after").offsetTop); // nothing is drawn that nobody can see
  if (scrollY < innerHeight * 0.3) trying = true;
  else if (trying && scrollY > innerHeight * 0.7) { trying = false; scene?.show(null); } // back to the story
  document.querySelector(".top").classList.toggle("over", scrollY > document.querySelector(".after").offsetTop - 60);
}

function nextDay() { // for the calendar in the story: tomorrow, but no Sunday
  const day = new Date(Date.now() + 864e5);
  if (!day.getDay()) day.setDate(day.getDate() + 1);
  return { name: day.toLocaleDateString("en-IN", { weekday: "long" }), number: String(day.getDate()) };
}

async function build() {
  const canvas = $("scene");
  try {
    const [three, kit, made] = await Promise.all([import(`/static/three.mjs${version}`), import(`/static/scene-kit.mjs${version}`), import(`/static/scene.mjs${version}`),
      ...['700 40px "Anek Latin"', '400 40px "Anek Devanagari"', '400 40px "Anek Tamil"'].map((font, n) => document.fonts.load(font, ["a", "क", "க"][n]))]);
    scene = await made.mount(three, kit.kit, canvas, { night: document.documentElement.dataset.theme === "dark", still: reduced.matches, day: nextDay() });
    canvas.classList.add("ready");
    const dress = () => scene.night(document.documentElement.dataset.theme === "dark");
    new MutationObserver(dress).observe(document.documentElement, { attributeFilter: ["data-theme"] });
    dress(); // the visitor may have changed the theme, or written to the agent, while the scene was being built
    if (talk.length) { scene.chat(messages()); scene.show(2); }
    follow();
  } catch (error) { // no WebGL here: a still picture of the same scene
    console.warn(error);
    canvas.hidden = true;
    canvas.parentElement.classList.add("flat");
  }
}
addEventListener("scroll", follow, { passive: true });
addEventListener("resize", follow);
if (document.readyState === "complete") build(); else addEventListener("load", build); // the words come first

// -- answer as the customer -----------------------------------------------------------

function ideas(list) {
  $("try-answers").replaceChildren(...list.map((text) => el("button", { type: "button", text, onclick: () => ask(text) })),
    ...(talk.length ? [el("button", { type: "button", class: "plain", text: "Start again", onclick: restart })] : []));
}

const messages = () => talk.filter(([mine]) => mine !== null); // without what the page itself says

function restart() {
  texts = [];
  talk = [];
  drawn = [];
  over = false;
  $("talked").hidden = $("trace").hidden = true;
  $("talked").replaceChildren();
  $("lead").hidden = $("try-note").hidden = false;
  $("lead").parentElement.classList.remove("talking");
  $("try-text").placeholder = FIRST[0];
  ideas(FIRST);
  scene?.show(null);
  $("try-text").focus();
}

function drawTalk(waiting) {
  $("lead").hidden = true;
  $("lead").parentElement.classList.add("talking");
  $("try-text").placeholder = "Write as the customer";
  $("talked").hidden = false;
  dots?.remove();
  dots = waiting || null;
  if (drawn.some((said, n) => said !== talk[n])) { $("talked").replaceChildren(); drawn = []; }
  const news = talk.slice(drawn.length).map(([mine, text]) => el("div", { class: mine === null ? "aside" : `bubble${mine ? " right" : ""}`, text }));
  $("talked").append(...news, ...(dots ? [dots] : [])); // only what is new, so that a screen reader does not read it all again
  drawn = [...talk];
  $("talked").scrollTop = $("talked").scrollHeight;
  scene?.chat(messages());
}

function trace(said) {
  const when = [said.day, said.slot].filter(Boolean).join(", ");
  const not = (said.not || []).map((what) => `not ${what}`).join(", ");
  const wish = WISH[said.wish] || [when, not].filter(Boolean).join(", ") || "No wish yet";
  const rows = [
    ["Understood", wish[0].toUpperCase() + wish.slice(1)],
    ...(said.for_the_courier ? [["For the courier", said.for_the_courier]] : []),
    ["Language", NAMES[said.language]],
    ["Read by", said.by === "reader" ? "our own small reader" : "fixed rules"],
    ["In the TMS", said.would.length ? "A real chat would write it now. This page does not." : "Nothing, until the customer says yes"],
  ];
  $("trace").replaceChildren(...rows.flatMap(([name, value]) => [el("dt", { text: name }), el("dd", { text: value })]));
  $("trace").hidden = false;
}

async function ask(text) {
  text = text.trim();
  if (!text || sending) return;
  if (over && /^(?:thanks?|thank you|thx|ok(?:ay)?|great|good|dhanyavaad|shukriya|nandri|धन्यवाद|शुक्रिया|நன்றி)[\s.!🙏👍]*$/iu.test(text)) { // the agent has nothing to answer to that here
    talk.push([true, text], [null, "This conversation has ended. Write something else, and a new one begins."]);
    drawTalk();
    return;
  }
  sending = true;
  clearInterval(typedBy);
  if (over || texts.length >= 6) { texts = []; talk = []; over = false; }
  texts.push(text);
  talk.push([true, text]);
  $("try-answers").replaceChildren();
  $("try-note").hidden = true;
  drawTalk(typing());
  scene?.show(2);
  try {
    const said = await api("/api/try", { texts });
    const booked = said.would.includes("reattempt");
    if (said.says) talk.push([false, said.says]);
    if (said.would.some((what) => what !== "opt_out")) talk.push([null, "That was a clear yes. A real chat now asks the TMS, and says “done” only once the TMS confirms it. This page changes nothing."]);
    drawTalk();
    trace(said);
    if (booked) {
      const [name, number] = said.day.split(" ");
      scene?.date(name, number, said.slot);
      scene?.show(3);
    }
    over = Boolean(said.would.length) || ["stop", "person"].includes(said.wish);
    if (over) $("try-text").placeholder = "Write to start a new conversation";
    ideas(said.answers);
    if (over) $("try-answers").prepend(el("a", { class: "button main", href: "/console", text: "Do it for real in the sandbox" }));
  } catch (error) {
    texts.pop();
    talk.pop();
    drawTalk();
    if (!talk.length) {
      $("talked").hidden = true;
      $("lead").hidden = false;
      $("lead").parentElement.classList.remove("talking");
    }
    $("try-text").value = text;
    $("try-note").hidden = false;
    $("try-note").textContent = error.status === 429 ? "That was a lot of messages. Please wait a minute." : error.message;
    ideas(talk.length ? [] : FIRST);
  }
  sending = false;
}

$("try").addEventListener("submit", (event) => {
  event.preventDefault();
  if (sending) return;
  const text = $("try-text").value || (talk.length ? "" : $("try-text").placeholder);
  $("try-text").value = "";
  ask(text);
});
document.querySelectorAll("[data-try]").forEach((button) => button.addEventListener("click", (event) => {
  if (sending) return;
  texts = [];
  talk = [];
  over = trying = false; // until the page has arrived at the top
  scrollTo({ top: 0, behavior: reduced.matches ? "auto" : "smooth" });
  ask(button.dataset.try);
  if (event.detail === 0) $("try-text").focus({ preventScroll: true }); // with the keyboard, you go on where the answer is
}));
if (TODAY === "Friday") ["tomorrow morning is fine", "kal subah theek hai", "कल सुबह ठीक है", "நாளை காலை சரி"].forEach((text, n) => { // the day after tomorrow is a Sunday
  const button = document.querySelectorAll("[data-try]")[n];
  button.dataset.try = button.textContent = text;
});
$("try-text").placeholder = FIRST[0];
ideas(FIRST);

// The empty box shows what customers write, one letter after the other.
const SHOWN = [FIRST[0], `${nextDay().name} evening please`, ...(SUNDAY_IS_NEXT ? ["सोमवार सुबह भेज दो", "திங்கள் மாலை அனுப்புங்கள்"] : ["कल सुबह भेज दो", "நாளை மாலை அனுப்புங்கள்"])];
if (!reduced.matches) {
  let word = 0, letters = SHOWN[0].length, pause = 24;
  typedBy = setInterval(() => {
    if (document.hidden || $("try-text").value) return;
    if (pause > 0) { pause -= 1; return; }
    const whole = [...new Intl.Segmenter().segment(SHOWN[word])].map((part) => part.segment); // a Hindi or Tamil sign is never cut in two
    if (letters >= whole.length) { word = (word + 1) % SHOWN.length; letters = 0; }
    letters += 1;
    const now = [...new Intl.Segmenter().segment(SHOWN[word])].map((part) => part.segment);
    $("try-text").placeholder = now.slice(0, letters).join("");
    if (letters >= now.length) pause = 24;
  }, 75);
}
