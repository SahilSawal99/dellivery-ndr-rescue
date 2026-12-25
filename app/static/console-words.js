// The words of the console: what each code from the server is called on the page.
const STATUS = { needs_desk: "Needs a person", waiting: "In progress", human: "With the desk", resolved: "Resolved", closed: "Closed", opted_out: "Opted out" };
const REASON = { CUSTOMER_NOT_REACHABLE: "Not reachable", ADDRESS_ISSUE: "Address problem", FUTURE_DELIVERY_REQUESTED: "Asked for later", CUSTOMER_REFUSED: "Refused", COD_NOT_READY: "Cash not ready" };
const LANGUAGE = { en: "English", hinglish: "Hinglish", hi: "Hindi", ta: "Tamil" };
const EVENT = {
  NDR_RECEIVED: "Delivery failed", CUSTOMER_CONTACTED: "Customer contacted", REMINDER_SENT: "Reminder sent", AI_READ: "Unclear message, read by AI",
  APP_READ: "Unclear message, read by our own reader", BRAND_ANSWERED: "Answered with a business rule",
  TMS_REATTEMPT_OK: "Re-attempt booked", TMS_ADDRESS_OK: "Address updated", TMS_PREPAID_OK: "Switched to online payment",
  TMS_RTO_OK: "Return confirmed", TMS_OPT_OUT_OK: "Opt-out recorded in the TMS", TMS_REATTEMPT_REJECTED: "TMS refused the re-attempt",
  TMS_ADDRESS_REJECTED: "TMS refused the address", TMS_PREPAID_REJECTED: "TMS refused the payment change", TMS_RTO_REJECTED: "TMS refused the return",
  DESK_ASKED_FOR_ADDRESS: "Desk changed the address", DESK_ASKED_FOR_ONLINE_PAYMENT: "Desk asked for online payment", WHATSAPP_FAILED: "WhatsApp message not delivered",
  DESK_WROTE: "Desk wrote to the customer", DESK_ASKED_FOR_REATTEMPT: "Desk asked for a re-attempt", DESK_ASKED_FOR_RETURN: "Desk asked for a return",
  DESK_TOOK_OVER: "Desk took over", DESK_HANDED_BACK: "Handed back to the agent", DESK_RESOLVED: "Marked resolved by the desk",
  CONVERSATION_NEEDS_DESK: "Passed to the desk", CONVERSATION_RESOLVED: "Resolved", CONVERSATION_CLOSED: "Closed politely",
  CONVERSATION_WAITING: "Conversation reopened", CONVERSATION_OPTED_OUT: "Customer opted out",
  PARCEL_OUT_FOR_DELIVERY: "Out for delivery", PARCEL_DELIVERED: "Delivered", PARCEL_FAILED_AGAIN: "Delivery failed again", PARCEL_RETURNED: "Went back to the brand",
  DELIVERY_FAILED_AGAIN: "Delivery failed again", DESK_ASSIGNED: "Case given", SUSPICIOUS_MESSAGE: "Suspicious message",
  WISH_FOR_THE_COURIER: "Wish for the courier", ABOUT_THE_COURIER: "What they say about the courier",
  TMS_CHANGE_NOT_SENT: "Not changed: the parcel is closed in the TMS",
  BOOKING_MOVED: "Moved by somebody else in the TMS", BOOKING_CANCELLED: "Cancelled by somebody else in the TMS", BOOKING_RETURNED: "Returned by somebody else in the TMS",
  INCIDENT_REPORTED: "Something went wrong, reported",
  PARCEL_STATUS_UNKNOWN: "The TMS reports a status we do not know", PRIORITY_RAISED: "Marked urgent", PRIORITY_LOWERED: "No longer urgent",
  TMS_REATTEMPT_GIVEN_UP: "Booking not confirmed, given up", TMS_ADDRESS_GIVEN_UP: "Address change not confirmed, given up", TMS_PREPAID_GIVEN_UP: "Payment change not confirmed, given up",
  TMS_RTO_GIVEN_UP: "Return not confirmed, given up", TMS_OPT_OUT_GIVEN_UP: "Opt-out not confirmed in the TMS, given up",
};
const OUTCOME = { booked: "Booked", out_for_delivery: "Out for delivery", delivered: "Delivered", failed_again: "Failed again", returned: "Went back" };
// The charts. STAGES is the order in every bar, and the server's (charts.py).
const STAGES = ["delivered", "booked", "returned", "open", "ended"];
const STAGE = { delivered: "Delivered", booked: "Booked", returned: "Sent back", open: "Still open", ended: "Ended, no delivery" };
const REPLY = { 5: ["5 min", "Within 5 minutes"], 15: ["15 min", "5 to 15 minutes"], 60: ["1 h", "15 minutes to 1 hour"], 180: ["3 h", "1 to 3 hours"], 720: ["12 h", "3 to 12 hours"], later: ["Later", "After more than 12 hours"], never: ["None", "No answer yet"] };
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const SAID = { our_write: "confirmed by the TMS", polling: "the TMS said so when we asked", webhook: "the TMS said so after its webhook" };
const RESOLUTION = { booked: "Booked again", returned: "Sent back", informed: "Question answered", brand_takes_over: "The brand takes over", not_reached: "Could not be reached", duplicate: "Same case twice", other: "Another way" };
const WRITE = { reattempt: "Book a re-attempt", address: "Change the address", prepaid: "Switch to online payment", rto: "Return the order", opt_out: "Record the opt-out" };
const WHY = {
  no_reply: "Never replied", went_quiet: "Went quiet halfway", wants_person: "Asked for a person", language: "Asks for another language", complaint: "Complained about the courier", damaged: "Parcel is damaged", not_understood: "Not understood three times", claim: "Says it is paid, delivered, or not them",
  question: "A business rule passes it on", brand_setting: "The brand wants a person", after_booking: "Wrote again after booking", tms_refused: "The TMS refused it",
  tms_down: "The TMS did not answer", no_link: "Payment link is missing", changed_elsewhere: "Somebody changed the booking in the TMS", paused: "The agent was paused", messages: "Wants fewer messages", no_consent: "No consent for WhatsApp, phone them", undelivered: "WhatsApp could not reach them", unanswered: "Their message could not be worked on", other: "Another reason",
};
const AUDIT = {
  SIGNED_IN: "Signed in", SIGN_IN_FAILED: "Wrong name or password", BRAND_ADDED: "Added a brand", BRAND_REMOVED: "Removed a brand", BRAND_CHANGED: "Changed a brand",
  DESK_TOOK_OVER: "Took over", DESK_HANDED_BACK: "Handed back", DESK_RESOLVED: "Marked resolved", DESK_ASSIGNED: "Gave the case", MESSAGE_SENT: "Wrote to the customer",
  ADDRESS_ASKED: "Changed an address", ONLINE_PAYMENT_ASKED: "Asked for online payment", ALERT: "Alert sent", ALERT_OVER: "Alert over",
  REATTEMPT_ASKED: "Asked for a re-attempt", RETURN_ASKED: "Asked for a return", PERSONAL_DATA_DELETED: "Deleted personal data", CHAT_LINK_MADE: "Made a chat link", CHAT_LINKS_REVOKED: "Ended chat links", KEYS_ROTATED: "Locked the TMS keys anew",
  NOTE_ADDED: "Wrote a note", PRIORITY_CHANGED: "Changed the urgency", TRIED_AGAIN: "Tried again", SET_ASIDE: "Set aside",
  CONSENT_RECORDED: "Recorded consents", CONSENT_WITHDRAWN: "Took back consents", DAILY_REPORT: "Sent the daily report", BACKUP_MADE: "Made a backup",
  AGENT_PAUSED: "Paused the agent", AGENT_RESUMED: "Let the agent go on", INCIDENT_REPORTED: "Reported an incident", INCIDENT_CLOSED: "Closed an incident", SESSIONS_ENDED: "Signed out everywhere",
};
const FILTERS = ["reason", "language", "brand", "only", "outcome"];
// What the desk looks at first. Each figure opens the list of exactly these cases.
const NOW = [
  { key: "pending", name: "Open cases", about: "Not settled yet, with the agent or with a person", list: { only: "open" } },
  { key: "urgent", name: "Urgent", about: "Marked urgent, and nobody has taken them", list: { only: "urgent" }, alert: true },
  { key: "at_risk", name: "Late or soon late", about: "Three quarters of the time to answer is over", list: { only: "risk" }, alert: true },
  { key: "replied", name: "Customers replied", about: "They wrote at least once", list: { only: "replied" } },
  { key: "with_agent", name: "With the agent", about: "The agent is talking with them", list: { status: "waiting" } },
  { key: "with_people", name: "With people", about: "Waiting for a person, or a person has them", list: { only: "people" } },
  { key: "booked", name: "Booked, not delivered yet", about: "The TMS has the booking. That is not a delivery", list: { outcome: "booked" } },
  { key: "delivered", name: "Delivered", about: "The TMS said so", list: { outcome: "delivered" } },
];
const ONLY = { mine: "My cases", urgent: "Urgent", risk: "Late or soon late", late: "Late", people: "With people", replied: "Customer replied", open: "Not settled yet" };
const DAYS = { 1: "Today", 7: "Last 7 days", 30: "Last 30 days", own: "Choose days..." };
const CHANGE = { REQUESTED: "Waiting to be sent", PROCESSING: "Sent, not confirmed yet", CONFIRMED: "Confirmed by the TMS", FAILED: "Refused or too late", NEEDS_HUMAN: "No answer: a person decides", REPLACED: "Replaced by a later wish", CANCELLED: "Undone in the TMS" };
const PAGES = { dashboard: "Dashboard", conversations: "Conversations", brands: "Brands", system: "System" };
const TONE = { friendly: "Friendly", formal: "Formal" };
const MAY = {
  prepaid: { name: "Offer online payment", off: "Off: it is not offered.", on: "Offered", no: "Not offered" },
  address: { name: "Change the address", off: "Off: it collects the address, and a person changes it.", on: "Agent", no: "A person" },
  rto: { name: "Return the order", off: "Off: a person decides.", on: "Agent", no: "A person" },
};
const DOES = {
  CUSTOMER_NOT_REACHABLE: "Asks which day and time suits them", ADDRESS_ISSUE: "Asks for the house number, a landmark and the pincode, then a day",
  FUTURE_DELIVERY_REQUESTED: "Books the day they choose", CUSTOMER_REFUSED: "Asks if they still want it, and returns it if not",
  COD_NOT_READY: "Offers online payment, or another day",
};
const SENT = { new: "waiting to be sent", sending: "being sent", unknown: "not sure it was sent", sent: "sent", delivered: "arrived", read: "read", failed: "not delivered" };
