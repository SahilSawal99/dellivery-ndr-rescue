# Audit, 24 December 2026

Written before anything was changed; only the last column of the findings came later. Every line was found by reading the code from the request to the database, or by running it. Code names are from commit `ff109b4`.

## Baseline

| Check | Result before the changes |
|---|---|
| Automated tests, SQLite and PostgreSQL | 2,019 pass |
| 300 sample conversations, with and without TMS faults | 300 right, 300 right |
| 128 held-out messages, our own reader | 94.5% right, 2.3% wrong action, 0 changes nobody asked for |
| Browser tests in the repository | none |
| A real WhatsApp message, a real delivery, a real customer | none |

## What exists already, and is reused

| Area | Where | State |
|---|---|---|
| Sign-in, three roles, limit on wrong passwords | `auth.py`, `may()` in `main.py` | Works. The cookie cannot be ended from the server |
| NDR intake by polling and webhook, one conversation for each NDR | `Service.poll_ndrs`, `work_on_news`, `Claim` | Works on several servers |
| Decisions | `agent.py`: rules decide, a reader only interprets | Works. Only a plain yes leads to a change in the TMS |
| Readers | `understand.py` (rules), `own_reader.py`, `reader.py` (OpenRouter) | The external model has never answered: HTTP 402 |
| Safe changes in the TMS | `Service._write`, `TmsWrite` | Saved first, same key on every retry, a person after 24 hours |
| Locks, limits and claims for several servers | `shared.py` | Works, tested with a killed server |
| WhatsApp | `whatsapp.py`, `channel.py` | Tested against a pretend Meta only |
| Desk: assign, take over, notes, urgent, clock | `desk.py`, `escalation.py` | Works, one case at a time |
| Audit log, timeline, metrics from the database | `AuditLog`, `Event`, `Desk.metrics` | Works. No dates or brand can be chosen |
| Restore after a disaster | `Service.catch_up`, `evals/restore_drill.py` | Practised |

## Findings

Risk is the risk of breaking something that works. High means many callers.

| # | Problem | Evidence | Change | Risk | Tests it needs | What came of it |
|---|---|---|---|---|---|---|
| 1 | **Broken.** Somebody moves or cancels our booking in the TMS, and the customer still sees "booked" | Run: `next_attempt` emptied, webhook taken, the chat still showed Saturday evening. `Service._look_up_outcome` never reads `next_attempt` | Compare it with what we booked. Update the chat, write it in the timeline, give it to the desk | Medium | Moved, cancelled, our own newer booking, several times, during a lost answer | Fixed: `outcomes.py`, `test_booking_reliability` |
| 2 | **Broken.** Between booking and the booked day nobody asks the TMS again | `check_outcomes` starts on the booked day | Ask every 6 hours before that day | Low | Found without a webhook, inside the request limit | Fixed: every 6 hours |
| 3 | **Broken.** A WhatsApp message with an unclear outcome stays unclear for ever | `channel._note` finds messages by Meta's id, which an unclear send never got | Send our own reference (`biz_opaque_callback_data`, in Meta's reference) and find it by that | Low | Unclear then delivered, unclear then failed, never sent twice | Fixed against a pretend Meta |
| 4 | **Broken.** News of a failed message is lost if it overtakes the answer to the send | `_conversation_of` finds nothing and the row is skipped | Same reference | Low | News before the answer | Fixed against a pretend Meta |
| 5 | The state of a booking has no name. `pending` can mean "not tried" or "we do not know" | `TmsWrite.status` | Derive REQUESTED, PROCESSING, CONFIRMED, FAILED, NEEDS_HUMAN from what is stored. No new column | Low | Every change of state | Done: `bookings.state`, plus REPLACED and CANCELLED |
| 6 | The desk cannot see the history of a booking or its key | `Desk.conversation` returns only waiting actions | Show each change with its state, tries, problem and key | Low | API and console | Done |
| 7 | Nobody can stop the agent without a restart | No such setting | Pause and resume, admins only, written in the audit log. STOP and unclear changes go on | Medium | Paused, resumed, test hooks not affected | Done: `pilot.py`, `test_pilot` |
| 8 | A pilot has no stop conditions and no place for mistakes | Text in `docs/pilot-readiness.md` only | Record incidents. The serious ones pause the agent by themselves | Medium | Each kind, pause, resume | Done |
| 9 | Figures cannot be limited to dates or a brand, and AI and desk rescues are not apart | `Desk.metrics(source)` | Two filters, rescues by who did them, by city and pincode, written definitions | Medium | Empty data, borders of a day, both databases | Done: `figures.py`, [metrics.md](metrics.md) |
| 10 | The pincode is not stored | `Service.start` drops it | Keep it in `order`, delete it with the address | Low | Deletion removes it | Done. Older parcels have none |
| 11 | Courier filter and rescue rate by courier are not possible | The TMS names no courier in any of the 2,000 events | **Blocked**: needs the field from Dellivery. Not invented | none | none | **Still blocked** |
| 12 | A stolen cookie works for up to 12 hours, also after signing out | `Auth.who` only checks the signature | Keep ended sessions, "sign out everywhere" | Medium | Old cookie refused, colleague not affected | Fixed: `sessions.py`, `test_security` |
| 13 | No second factor at sign-in | `auth.py` | One-time codes (RFC 6238), optional for each person | Medium | RFC's own examples, no code used twice | Done: `OPS_TOTP`. Since the second audit, production does not start without it for every admin |
| 14 | Cases are assigned one by one. No search by phone. "Late" is shown, the time left is not | `Desk.assign`, `Desk.conversations`, `caseTag` | Bulk assign, search by a full number through its hash, a countdown | Low | Limits, roles, no number in a log or address | Done |
| 15 | The dashboard hides what is waiting now | Four cards, all about results | A row of eight figures for now | Low | Each figure | Done |
| 16 | A customer has no button for a person, and no sign that a message arrived | `chat.js` | Both | Low | Browser | Done |
| 17 | The held-out messages miss five kinds: incomplete, contradicting, refusing, unrelated, dictated | `evals/heldout.jsonl` | Add them, written before the first run, and publish the first result | none | The report runs again with the same result | Done: 112 more messages. At first sight 80.0% and 40.6% right, which led to fixes. [All figures](ai-evaluation.md) |
| 18 | No separate safety suite | Checks are spread over several files | One file for false confirmations and actions nobody asked for | none | Itself | Done: `test_ai_safety` |
| 19 | Large files with several jobs: `create_app` has 470 lines, `console.js` 930, `service.py` 886, `desk.py` 676 | Line counts | Split by job, one step at a time, names and addresses unchanged | High | The full suite after each step | Done. Largest then: `agent.py` 807 and `understand.py` 776 lines, left on purpose. Days and times moved out of the second into `when.py`. On 26 December, after many more rules: `agent.py` 1,261, `when.py` 853, `understand.py` 685 |
| 20 | On shutdown the background jobs are cut off, and database connections stay open | `lifespan` sets a flag and leaves | Wait for the current job, then close | Low | Shutdown during a job | Fixed: 15 seconds to finish |
| 21 | A database that hangs holds a request without an end | `Database` sets no time limit | Limits for connecting and for a statement | Medium | PostgreSQL | Fixed: 10 seconds to connect, 30 for a statement |
| 22 | An unexpected error is logged, but raises no alert | `log_and_catch` | Count them, alert | Low | An error becomes an alert | Done |
| 23 | No browser test runs in CI | `checks.yml` | A small suite with a real browser | Low | Itself | Done: `browser_tests`, in Chromium |
| 24 | No API document, and two documents name code that has moved | `docs/` | Write it, correct them | none | A test compares it with the routes | Done: [api.md](api.md), `test_docs` |

Found on the way, and not in this list: an outcome that the code did not know counted as a success (`agent.finish`), and a correction in the same message did not count for paying and returning ("I'll pay online, no, leave it cash"). Both are fixed, with tests.

## What will not be changed

- **The decision rules in `agent.py`.** 713 lines, one job, and the part with the most tests. Splitting it would add risk and help nobody.
- **The database's names.** `rescued` means booked, for historical reasons. Renaming it would break the console and every saved figure. The new definitions say so.
- **`Service` keeps its public methods.** Parts move out behind them, so that tests and tools need no change.
- **The addresses and names of the test hooks.**

## Blocked from outside

| Needed | For |
|---|---|
| Credit on the OpenRouter account | Measuring the external model |
| A Meta business account, number and approved templates | Any real WhatsApp message |
| Dellivery's production TMS, with its real status words and webhook signature | Real bookings and proof of a delivery |
| A courier name in the TMS | Results by courier |
| An independent security test | Real customers' data |
| Real customers who agreed to it | Every business figure |

# Second audit: what works only with a pretend service

24 December 2026, evening, from commit `b5afbb9`. The question was no longer "does the code work" but "what has met the real thing".

**Baseline:** 2,490 tests on SQLite and 2,491 on PostgreSQL, 51 in a browser, 8 of 8 conversations on the live site with the real TMS sandbox.

**PASS**: seen working against the real thing, or it needs nothing from outside. **PARTIAL**: works, but part of it was never seen for real. **BLOCKED**: needs an account or a decision that this project cannot make. **FAIL**: missing or wrong.

| Area | Before | After | What was missing, and what came of it |
|---|---|---|---|
| TMS sandbox | PARTIAL | **PASS** | No test asked the real sandbox what our pretend one assumes. Now `evals.tms_contract` does: 17 of 17. It showed that the TMS **accepts a booking for a parcel that is already going back**. Now we look at the parcel first and send nothing |
| Production TMS | BLOCKED | BLOCKED | No access. Its status words and its signature are unknown |
| WhatsApp, the code | PARTIAL | PARTIAL | Checked against the examples in Meta's own documentation (`tests/meta_examples.json`), no longer only against our reading of it |
| WhatsApp, for real | BLOCKED | BLOCKED | No business account. Nothing was ever sent |
| Consent to WhatsApp | **FAIL** | **PASS** | Nothing recorded it. Now nobody is written to without a recorded yes, its place and its day |
| Our own reader | PASS | PASS | 80 new messages, 85.0% right at first sight. New: how sure it is against how often it is right. "STOP" beside an insult was not obeyed; fixed |
| The AI model | BLOCKED | BLOCKED | Asked again: `402 Payment Required` |
| The desk | PARTIAL | **PASS** | More than 1,000 cases could not be reached. Now page by page. Every address is checked for its role on the server |
| Second step at sign-in | PARTIAL | **PASS** | It was optional. Production now needs it for every admin, and refuses the demo's password |
| Backups | **FAIL** | PARTIAL | Only a line in a document. Now a command that encrypts, reads back and checks each one, an alert when there is none, and a restore from it on every push. Nobody runs it each night yet: no production server exists |
| Figures | PARTIAL | **PASS** | How often the TMS and WhatsApp fail was not a figure. A booking is not a delivery anywhere |
| Pilot rules | PARTIAL | **PASS** | They were text. Now the server contacts nobody until its list is complete, stops by itself, and reports each morning |
| Production server | PARTIAL | BLOCKED | A blueprint of its own, `render.production.yaml`, never used. It needs a paid plan, a new database and the production TMS |
| Outside security test | BLOCKED | BLOCKED | [The brief for it](penetration-test.md) is written |

## Works only with a pretend service

- Every WhatsApp message: templates, buttons, states, limits, lost answers, STOP from a phone
- "Out for delivery", "delivered" and "failed again", so also every delivered rescue, time to delivery and cost per delivery
- Somebody moving or cancelling our booking in the TMS
- A lost answer, a slow or a broken TMS. The sandbox cannot be told to fail
- The AI model through OpenRouter
- The browser tests, the load test and three servers at once: they would break the sandbox's limit of 30 requests a minute
- Alerts and the daily report: no team chat is connected

# Third look: the finished product

The evening of 24 December, on the live version `6c47e3a`, with 82 new conversations. 70 were right ([testing.md](testing.md#whole-conversations)). The other 12 and the rest of the review showed:

| | Gap | Now |
|---|---|---|
| 1 | "Can you come tomorrow?" was not taken as a wish | Fixed, in four languages |
| 2 | "I was at my shop, come tomorrow evening": the shop became the address | Fixed. Looking for more of the kind also showed that "don't come tomorrow" was offered tomorrow, and that "before 12" became the afternoon. [Better, not perfect](testing.md#days-and-hours-that-do-not-suit): 36 of 48 new conversations about it were right, 28 with the version before |
| 3 | Addresses were saved with words that do not belong to them | Fixed for all 72 in our list ([tests/everyday_addresses.txt](../tests/everyday_addresses.txt)). Real ones will be stranger |
| 4 | "I already got this parcel" was offered a return | Fixed: a person gets the case |
| 5 | No AI language model on the live site | **Open:** the account has no credit |
| 6 | At the TMS's limit one answer took 52 seconds | Better: on a busy key we ask less, and spread the last requests of a minute. On the live site, with 12 customers one after another, the slowest answer now took 10 seconds in one run and 15 in another. More than 30 requests a minute is still a queue |
| 7 | The uptime check came after 5 to 9 hours, and the documents promised 3 | The documents say what happens, and we ask GitHub for every hour. A real pilot needs a monitor outside of GitHub |
| 8 | A README of 4,900 words | 1,500, and the details have their own pages |
| 9 | WhatsApp, the production TMS and a real delivery were never tried | **Open:** it needs Dellivery and Meta |

# Fourth look: what customers write

25 December, with 471 new conversations and long lists of single messages. [What was right at first sight](testing.md#what-the-review-of-25-december-found). The worst that it showed, all fixed with tests:

| | Gap | Now |
|---|---|---|
| 1 | "I never refused it", as the answer to our summary, booked the delivery without a yes to the day | They hear the day once more. `evals.robust` now plays every message we have at 25 points of a chat |
| 2 | "its its its its ..." kept the server busy for minutes: 42 patterns could read the same words in two ways | None can, and a test tries every pattern of the app |
| 3 | "Don't message, just come tomorrow" was an opt-out. After one, the TMS books nothing more, so the parcel was lost | We go on, and say how to stop the messages. "Never message me again" is still an opt-out, and the desk sees what else they wanted |
| 4 | "Bina phone kiye mat aana" (do not come without calling) was noted for the courier as the opposite | Read right, in all 15 wordings of our list |
| 5 | "Deliver it", without a day, was not understood in 60 of 100 wordings | All 100 lead to the question for a day. New wordings will still be missed |
| 6 | At "Which landmark is near you?" every sentence was saved, also "I told you already" | Only a place is |
| 7 | Tags and orders to a machine could stand in a saved address | They are taken out |
| 8 | "In Telugu please", as the third message in a row that got us no further, brought in a person but left our question open. An "ok" to "a person will look at it" then booked the day. A random chat of `evals.robust` found it | The question is dropped, as whenever a person takes over, and the check now looks for that in every answer |
