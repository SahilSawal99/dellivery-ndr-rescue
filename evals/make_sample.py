"""
Makes app/sample.jsonl: two weeks of made-up customers for the console's "Sample" view.

    python -m evals.make_sample

Only the customers are invented: names, orders, addresses and what they write. Every answer, booking, reminder and
hand-over comes from the real agent, held against the pretend TMS, at the simulated time. The mix of reasons and
languages follows the client's own file of 2,000 failed deliveries. How many customers reply (about 2 in 3), and how
many parcels then arrive, is our guess: nobody has measured it. So these figures show how the console works, and
prove nothing about results.

Each day of the two weeks has finished cases, and a few that are still open at the moment somebody looks.
app/sample.py moves them to today's dates.
"""
import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app import dates, own_reader
from app.db import Conversation, Database, Event, Message, TmsWrite, utc
from app.desk import Desk
from app.replies import LANGUAGES, day_name
from app.service import Service
from app.tms import RateLimiter, TmsClient
from app.understand import understand
from evals.fake_tms import FakeTms

FILE = Path(__file__).parent.parent / "app" / "sample.jsonl"
MONDAY = date(2026, 12, 7)
PER_DAY, OPEN_PER_DAY = {5: 13, 6: 4}, 7  # Saturday, Sunday; other days 15
REASONS = {"CUSTOMER_NOT_REACHABLE": 757, "ADDRESS_ISSUE": 462, "FUTURE_DELIVERY_REQUESTED": 270, "CUSTOMER_REFUSED": 266, "COD_NOT_READY": 245}
REMARKS = {"CUSTOMER_NOT_REACHABLE": ["Phone switched off, no answer at door"], "FUTURE_DELIVERY_REQUESTED": ["Customer asked to come later"],
           "ADDRESS_ISSUE": ["Pincode mismatch", "Address incomplete, house number missing", "Could not locate, landmark needed"],
           "CUSTOMER_REFUSED": ["Refused at door", "Customer says not ordered"], "COD_NOT_READY": ["Customer did not have cash"]}
ORDERS = {"The Souled Store": [("Oversized cotton T-shirt", 799), ("Printed joggers", 1299)], "Bombay Shaving Co": [("Trimmer", 1499), ("Shaving kit", 995)],
          "boAt": [("Wireless earbuds", 1799), ("Smart watch", 2499), ("Neckband", 1099)], "Lenskart Lite": [("Blue-light glasses", 1000), ("Sunglasses", 1250)],
          "Sugar Cosmetics": [("Matte lipstick", 499), ("Kajal, set of 2", 398)], "Snitch": [("Linen shirt", 1399), ("Kurta", 1199)],
          "Wakefit": [("Memory foam pillow", 899), ("Mattress protector", 1149)], "Bewakoof": [("Graphic T-shirt", 449), ("Hoodie", 1099)],
          "Plum": [("Green tea face wash", 345), ("Vitamin C serum", 550)], "Mamaearth": [("Onion shampoo", 349), ("Face wash, pack of 2", 498)]}
PEOPLE = {"en": "Rohan Mehta,Anita Fernandes,Kabir Khanna,Nisha Pillai,Arjun Nair,Tara D'Souza,Varun Bhatia,Meera Iyengar,Dev Malhotra,Rhea Thomas,"
                "Nikhil Rao,Pooja Hegde,Samir Contractor,Leena Joseph,Aditya Kulkarni,Farah Sheikh,Ishaan Bose,Kavita Menon,Neil Pereira,Shruti Desai",
          "hinglish": "Amit Verma,Priya Gupta,Rahul Yadav,Neha Agarwal,Deepak Chauhan,Simran Kaur,Vikas Tiwari,Ankita Saxena,Mohit Jain,Payal Rathore,"
                      "Gaurav Mishra,Shalini Bansal,Imran Qureshi,Komal Arora,Sandeep Rawat,Ritika Kapoor,Harsh Solanki,Zoya Ansari,Nitin Goyal,Aarti Bisht",
          "hi": "Suresh Kumar,Sunita Devi,Ramesh Prasad,Geeta Sharma,Manoj Pandey,Rekha Singh,Ashok Dubey,Kiran Kumari,Rajesh Maurya,Pushpa Shukla,"
                "Vinod Rajput,Seema Mishra,Dinesh Tripathi,Anju Verma,Mahesh Lal,Savita Jha,Pramod Sinha,Usha Rani,Santosh Gupta,Meena Bharti",
          "ta": "Karthik Raman,Lakshmi Narayanan,Senthil Kumar,Revathi Mohan,Murugan Selvam,Divya Bharathi,Prakash Sundaram,Kavitha Rajan,Arun Pandian,"
                "Janani Suresh,Vignesh Babu,Malathi Krishnan,Saravanan Pillai,Anitha Raj,Bala Subramani,Nithya Kannan,Ganesh Moorthy,Uma Shankar,Dinesh Karthik,"
                "Sangeetha Vel"}
CITIES = {"en": ["Mumbai", "Bengaluru", "Pune", "Hyderabad"], "hinglish": ["Delhi", "Jaipur", "Pune", "Mumbai"],
          "hi": ["Lucknow", "Patna", "Jaipur", "Delhi"], "ta": ["Chennai", "Coimbatore"]}
ADDRESSES = {"Mumbai": ("Flat 604, Sai Darshan, Andheri West", "Lotus Petrol Pump", "400053"), "Bengaluru": ("No 18, 3rd Cross, Indiranagar", "Metro station", "560038"),
             "Pune": ("Flat 9B, Tulsi Heights, Kalyani Nagar", "Joggers Park", "411006"), "Hyderabad": ("Plot 42, Madhapur", "Image Hospital", "500081"),
             "Delhi": ("House 77, Block C, Lajpat Nagar", "Central Market", "110024"), "Jaipur": ("12 Vijay Path, Mansarovar", "Rajat Path chauraha", "302020"),
             "Lucknow": ("203 Sector 9, Indira Nagar", "Munshi Pulia", "226016"), "Patna": ("House 27, Road 5, Kankarbagh", "Water tank", "800020"),
             "Chennai": ("No 14, 2nd Street, Adyar", "Adyar Bakery", "600020"), "Coimbatore": ("Door no 56, Thadagam Road, RS Puram", "Annapoorna Hotel", "641002")}

# What customers write. {day} and {slot} are filled in from the words below.
DAYS = {"en": ["today", "tomorrow", "day after tomorrow"], "hinglish": ["aaj", "kal", "parso"], "hi": ["आज", "कल", "परसों"], "ta": ["இன்னைக்கு", "நாளைக்கு", "நாளை மறுநாள்"]}
SLOTS = {"en": {"morning": ["morning", "before 11 am"], "afternoon": ["afternoon", "around 2 pm"], "evening": ["evening", "after 6 pm"]},
         "hinglish": {"morning": ["subah", "subah 10 baje"], "afternoon": ["dopahar", "dopahar 2 baje"], "evening": ["shaam ko", "shaam 6 baje ke baad"]},
         "hi": {"morning": ["सुबह"], "afternoon": ["दोपहर"], "evening": ["शाम को", "शाम 6 बजे के बाद"]},
         "ta": {"morning": ["காலையில்"], "afternoon": ["மதியம்"], "evening": ["மாலை", "சாயங்காலம்"]}}
SAYS = {
    "en": {"book": ["Sorry, I was in a meeting. Can you come {day} {slot}?", "{day} {slot} please", "please deliver {day}, {slot}", "I am home {day} {slot}"],
           "book_day": ["{day} works", "please come {day}", "can you send it {day}?"], "slot": ["{slot}", "{slot} is best"], "day": ["{day} {slot}"],
           "yes": ["yes", "Yes, correct", "yes please", "ok, confirm it"], "bye": ["thanks!", "ok thank you", None, None, None],
           "return": ["I don't want it any more", "Please cancel, I bought it elsewhere", "I never ordered this"],
           "online": ["Can I pay online instead?", "I will pay by UPI", "no cash at home, can I pay by card?"],
           "discount": ["Give me 20% off and I will take it", "any discount if I take it now?"], "person": ["I want to talk to a person", "please connect me to customer care"],
           "stop": ["STOP"], "side": ["is this a bot?", "how much do I have to pay?", "do you deliver on Sundays?", "is this genuine?"],
           "address": ["{line}, near {mark}, {pin}", "Correct address: {line}, landmark {mark}, pincode {pin}"], "paid": ["I already paid online"]},
    "hinglish": {"book": ["bhai {day} {slot} bhej do", "{day} {slot} aa jao, ghar pe hu", "call miss ho gaya, {day} {slot} de dena"],
                 "book_day": ["{day} bhej do", "{day} chalega"], "slot": ["{slot}", "{slot} theek hai"], "day": ["{day} {slot}"],
                 "yes": ["haan", "haan ji", "haan sahi hai", "ok kar do"], "bye": ["thank you bhai", "ok thanks", None, None, None],
                 "return": ["nahi chahiye ab, wapas le jao", "maine order nahi kiya tha", "cancel kar do bhai"],
                 "online": ["online payment ho jayega kya?", "UPI se pay kar du?", "cash nahi hai, online kar du"],
                 "discount": ["100 rs kam karo to le lunga", "kuch discount milega?"], "person": ["kisi insaan se baat karao", "customer care se baat karni hai"],
                 "stop": ["STOP"], "side": ["ye bot hai kya?", "kitne paise dene hai?", "sunday ko delivery hoti hai?"],
                 "address": ["{line}, {mark} ke paas, {pin}", "sahi address: {line}, landmark {mark}, pin {pin}"], "paid": ["maine already pay kar diya hai"]},
    "hi": {"book": ["{day} {slot} भेज दीजिए", "फोन नहीं उठा पाया, {day} {slot} आ जाइए", "{day} {slot} ठीक रहेगा"],
           "book_day": ["{day} भेज दीजिए", "{day} आ जाइए"], "slot": ["{slot}"], "day": ["{day} {slot}"],
           "yes": ["हाँ", "हाँ जी", "हाँ, सही है", "जी हाँ"], "bye": ["धन्यवाद", None, None],
           "return": ["अब नहीं चाहिए, वापस ले जाइए", "मैंने यह ऑर्डर नहीं किया"], "online": ["ऑनलाइन पेमेंट कर सकते हैं क्या?", "UPI से पैसे दे दूँ?"],
           "discount": ["थोड़ा कम कर दीजिए तो ले लूँगा", "कुछ छूट मिलेगी?"], "person": ["किसी इंसान से बात कराइए", "कस्टमर केयर से बात करनी है"],
           "stop": ["STOP"], "side": ["कितने पैसे देने हैं?", "क्या यह रोबोट है?"], "address": ["{line}, {mark} के पास, {pin}"], "paid": ["मैंने पैसे पहले ही दे दिए हैं"]},
    "ta": {"book": ["{day} {slot} கொண்டு வாங்க", "போன் எடுக்க முடியல, {day} {slot} வாங்க", "{day} {slot} ஓகே"],
           "book_day": ["{day} கொண்டு வாங்க", "{day} ஓகே"], "slot": ["{slot}"], "day": ["{day} {slot}"],
           "yes": ["ஆமா", "ஆமாம்", "சரி", "ஆமாம் சரி"], "bye": ["நன்றி", None, None],
           "return": ["வேண்டாம், திரும்ப எடுத்துக்கோங்க", "நான் ஆர்டர் பண்ணவே இல்ல"], "online": ["ஆன்லைன்ல பணம் கட்டலாமா?", "UPI ல கட்டட்டுமா?"],
           "discount": ["கொஞ்சம் குறைச்சா வாங்கிக்கிறேன்", "டிஸ்கவுண்ட் கிடைக்குமா?"], "person": ["ஒரு ஆள் கிட்ட பேசணும்"],
           "stop": ["STOP"], "side": ["எவ்வளவு பணம் கட்டணும்?", "இது ரோபோவா?"], "address": ["{line}, {mark} அருகில், {pin}"], "paid": ["நான் ஏற்கனவே பணம் கட்டிட்டேன்"]},
}
# What the customer has in mind, for each reason. "book" can come after any of the others.
PLANS = {"CUSTOMER_NOT_REACHABLE": {"book": 62, "side": 12, "return": 6, "online": 6, "person": 5, "stop": 4, "unclear": 5},
         "ADDRESS_ISSUE": {"address": 84, "person": 8, "return": 5, "unclear": 3}, "FUTURE_DELIVERY_REQUESTED": {"book": 78, "side": 10, "return": 6, "online": 6},
         "CUSTOMER_REFUSED": {"return": 50, "discount": 24, "book": 14, "stop": 7, "unclear": 5}, "COD_NOT_READY": {"online": 62, "book": 28, "paid": 5, "side": 5}}
DESK = {"book": {"en": "Hello, this is {who} from Dellivery. I will book {when} for you.", "hinglish": "Namaste, main Dellivery se {who}. {when} book kar rahi hoon.",
                 "hi": "नमस्ते, मैं डेलिवरी से {who}। {when} बुक कर रही हूँ।", "ta": "வணக்கம், டெலிவரியில் இருந்து {who}. {when} பதிவு செய்கிறேன்."},
        "help": {"en": "Hello, this is {who} from Dellivery. I have looked into it and will call you now.", "hinglish": "Namaste, main Dellivery se {who}. Maine dekh liya hai, abhi call karti hoon.",
                 "hi": "नमस्ते, मैं डेलिवरी से {who}। मैंने देख लिया है, अभी फोन करती हूँ।", "ta": "வணக்கம், டெலிவரியில் இருந்து {who}. பார்த்துவிட்டேன், இப்போது அழைக்கிறேன்."}}
WHO = {"asha": {"en": "Asha", "hinglish": "Asha", "hi": "आशा", "ta": "ஆஷா"}, "nandini": {"en": "Nandini", "hinglish": "Nandini", "hi": "नंदिनी", "ta": "நந்தினி"},
       "zainab": {"en": "Zainab", "hinglish": "Zainab", "hi": "ज़ैनब", "ta": "ஸைனப்"}}
rng = random.Random(7)  # the same file each time


def pick(weights: dict[str, int]) -> str:
    return rng.choices(list(weights), list(weights.values()))[0]


class Case:
    """One customer from the failed delivery to the end, or to the moment when we stop looking."""
    def __init__(self, n: int, day: int, still_open: str) -> None:
        self.n, self.day, self.open = n, day, still_open
        self.now = datetime.combine(MONDAY + timedelta(days=day), datetime.min.time(), dates.IST) + timedelta(minutes=rng.randint(9 * 60, 19 * 60))
        dates.now = lambda: self.now
        self.language = pick({"hi": 28, "hinglish": 27, "en": 30, "ta": 15})
        self.reason, self.brand = pick(REASONS), rng.choice(list(ORDERS))
        self.item, amount = rng.choice(ORDERS[self.brand])
        self.fake, city = FakeTms(), rng.choice(CITIES[self.language])
        self.awb = self.fake.add(f"SAMPLE{100000 + 7919 * n % 900000}", self.reason, {"hinglish": "hi"}.get(self.language, self.language),
                                 city, ADDRESSES[city][2], rng.choice(REMARKS[self.reason]), self.brand)
        ndr = self.fake.ndrs[self.awb]
        self.city = ndr["address"]["city"]
        ndr["address"]["line1"] = ADDRESSES[self.city][0].split(", ", 1)[1]
        ndr["customer"]["name"], ndr["items"][0]["name"], ndr["cod_amount"] = PEOPLE[self.language].split(",")[n % 20], self.item, amount
        client = TmsClient("http://tms", "k", transport=self.fake.transport, limiter=RateLimiter(10_000), sleep=lambda _: None)
        self.service = Service(Database("sqlite://"), lambda _: client, timedelta(hours=1))
        self.desk = Desk(self.service)
        self.id, _ = self.service.start(self.awb, "k")
        self.offset = rng.choice([0, 1, 1, 1, 1, 2])
        self.slot = rng.choice(["morning", "afternoon", "evening", "evening"])

    def wait(self, low: float, high: float) -> None:
        self.now += timedelta(minutes=rng.uniform(low, high))

    def row(self) -> Conversation:
        with self.service.db.session() as s:
            return s.get(Conversation, self.id)

    def says(self, what: str) -> None:
        bookable = [d for d in dates.bookable_days() if dates.open_slots(d)]
        wanted = min((d for d in bookable if d >= dates.today() + timedelta(days=self.offset)), default=bookable[-1])
        offset, language = (wanted - dates.today()).days, self.language
        day = DAYS[language][offset] if offset < 3 else day_name(wanted, language).split()[0]
        slot = self.slot if self.slot in dates.open_slots(wanted) else dates.open_slots(wanted)[-1]
        line, mark, pin = ADDRESSES[self.city]
        text = rng.choice(SAYS[language][what])
        if text:
            text = text.format(day=day, slot=rng.choice(SLOTS[language][slot]), line=line, mark=mark, pin=pin)
            self.service.receive(self.id, text if rng.random() < .5 else text[0].upper() + text[1:])

    def play(self) -> bool:
        """False if it did not go as this customer meant it to, so it is not a good example."""
        if self.open == "waiting" or (not self.open and rng.random() < .33):
            return self.silent()
        plan, late = pick(PLANS[self.reason]), None
        if self.open:
            plan = {"needs_desk": rng.choice(["person", "paid"]), "human": "person", "talking": "book_day"}[self.open]
        self.wait(1, 45 if not self.open else 6)
        if plan == "book" and rng.random() < .35:
            plan = "book_day"
        if plan == "unclear":
            self.service.receive(self.id, self.unclear())
        else:
            self.says(plan)
        for _ in range(7):
            c = self.row()
            state, self.offset = c.state, max(self.offset, 1)
            if c.status == "needs_desk":
                return self.at_the_desk()
            if c.status != "waiting":
                break
            if self.open == "talking" or (not self.open and state["booked"] is None and rng.random() < .04):
                late = "quiet"
                break
            self.wait(.5, 9)
            asks = state["awaiting"]
            if asks in ("confirm", "city"):
                self.says("yes")
            elif asks in ("address", "line1", "landmark", "pincode"):
                self.says("address")
            elif asks == "slot":
                self.says("slot")
            else:
                self.says("day")
        c = self.row()
        if self.open:
            return self.open == "talking" and c.status == "waiting"
        if late:
            return self.silent()
        if c.status == "resolved" and c.state["booked"]:
            self.wait(.3, 2)
            self.says("bye")
        return c.status in ("resolved", "closed", "opted_out") and self.row().status == c.status

    def unclear(self) -> str:
        """A line that only our own small reader understands."""
        lines = [line.split("|", 3) for line in (Path(__file__).parent / "examples" / f"{self.language}.txt").read_text("utf-8").splitlines()]
        meaning = "return" if self.reason == "CUSTOMER_REFUSED" else "another_time"
        return rng.choice([line[3] for line in lines if line[0] == meaning and 15 < len(line[3]) < 70 and understand(line[3]).puzzling and own_reader.read(line[3])])

    def silent(self) -> bool:
        if self.open == "waiting":
            return True
        for _ in range(2):
            self.now += timedelta(minutes=61)
            self.service.send_due_reminders()
        return self.at_the_desk()

    def at_the_desk(self) -> bool:
        if self.open == "needs_desk":
            return True
        if self.open == "talking":
            return False
        opens = self.now.replace(hour=9, minute=5)
        if self.now.hour >= 21:
            self.now = opens + timedelta(days=1)
        self.wait(3, 75 if rng.random() < .2 else 35)
        who = rng.choice(list(WHO))
        self.desk.take_over(self.id, who)
        books = rng.random() < .45 and self.row().order["reason"] != "CUSTOMER_REFUSED"
        day = next(d for d in dates.bookable_days() if d > dates.today())
        self.wait(1, 6)
        text = DESK["book" if books else "help"][self.language].format(who=WHO[who][self.language], when=day_name(day, self.language))
        self.desk.send(self.id, text, by=who)
        if self.open == "human":
            return True
        self.wait(1, 5)
        if books:
            self.desk.act(self.id, "reattempt", day, "evening", who)
        self.wait(2, 12)
        self.desk.resolve(self.id, who)
        return True

    def saved(self) -> dict:
        """Times as minutes after the start of its first day, and dates as {+1}, so that they can be moved."""
        first = datetime.combine(MONDAY + timedelta(days=self.day), datetime.min.time(), dates.IST)
        minutes = lambda at: at and round((utc(at) - first).total_seconds() / 60, 1)

        def movable(text: str) -> str:
            for n in range(-1, 8):
                day = first.date() + timedelta(days=n)
                text = text.replace(day.isoformat(), f"{{{n}}}")
                for language in LANGUAGES:
                    text = text.replace(day_name(day, language), f"{{{n}:{language}}}")
            return text
        with self.service.db.session() as s:
            c = s.get(Conversation, self.id)
            fate = pick({"delivered": 80, "failed_again": 13, "returned": 7}) if c.outcome == "booked" else ""
            last = max(minutes(m.at) for m in s.scalars(select(Message)))
            return {"n": self.n, "day": self.day, "open": self.open, "fate": fate, "last": max(last, minutes(c.updated_at)),
                    "c": {"awb": c.awb, "ndr_id": c.ndr_id, "order": c.order, "state": json.loads(movable(json.dumps(c.state))), "language": c.language,
                          "status": c.status, "outcome": c.outcome, "assigned_to": c.assigned_to, "desk_reason": c.desk_reason,
                          **{name: minutes(getattr(c, name)) for name in (
                              "created_at", "customer_replied_at", "reminded_at", "resolved_at", "desk_since", "desk_answered_at", "updated_at", "outcome_at")}},
                    "messages": [[m.sender, minutes(m.at), movable(m.text)] for m in s.scalars(select(Message).order_by(Message.id))],
                    "events": [[e.type, minutes(e.at), movable(e.detail)] for e in s.scalars(select(Event).order_by(Event.id))],
                    "writes": [[w.action, minutes(w.created_at), json.loads(movable(json.dumps(w.payload, ensure_ascii=False)))] for w in s.scalars(select(TmsWrite))]}


def main() -> None:
    lines, n, left_out = [], 0, 0
    for day in range(14):
        wanted = [""] * PER_DAY.get(day % 7, 15) + ["needs_desk", "needs_desk", "needs_desk", "human", "talking", "waiting", "waiting"][:OPEN_PER_DAY]
        for still_open in wanted:
            while True:
                n += 1
                case = Case(n, day, still_open)
                if case.play():
                    break
                left_out += 1
            lines.append(json.dumps(case.saved(), ensure_ascii=False, separators=(",", ":")))
    FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(lines)} customers in {FILE.name}, {FILE.stat().st_size // 1024} KB; {left_out} left out because the chat did not end as they meant it to")


if __name__ == "__main__":
    main()
