# Every check, and its result

Each figure comes from the command beside it, run on 25 December 2026. Who wrote the messages matters as much as the result, so that is said too.

## The commands

```bash
pytest                                                       # unit and integration tests, no network
bash tests/by_file.sh                                        # the same tests, four files at a time, as on every push
pytest browser_tests                                         # in a real browser. First: pip install -r requirements-browser.txt && playwright install chromium
python -m evals.run_samples path/to/sample_conversations.jsonl           # the 300 samples of the brief
python -m evals.run_samples path/to/sample_conversations.jsonl --faults  # with the TMS failing
python -m evals.fresh                                        # 240 conversations by independent testers. --faults here too
python -m evals.review                                       # 673 conversations of our own reviews. --faults here too
python -m evals.ai_eval                                      # 320 held-out messages, without and with our own reader; --live adds the AI model
python -m evals.unclear                                      # 120 unclear messages, with every reader we have
python -m evals.unseen                                       # 400 more, and 347 questions about a brand's rules
python -m evals.robust                                       # every message we have at 25 points of a chat, and 6,000 random chats
python -m evals.by_language                                  # each language by itself; fails below its floor
python -m evals.cost path/to/sample_conversations.jsonl      # cost per rescued shipment
python -m evals.pilot                                        # from the failed delivery to the delivered parcel, and 11 things that go wrong
python -m evals.load_test 100 3                              # 100 customers at once, the TMS taking 3 seconds
python -m evals.load_test 100 0.2 --limit                    # the same with the TMS's limit of 30 requests a minute
python -m evals.live_check http://localhost:8000             # a running server and the real sandbox
python -m evals.pilot --sandbox                              # the pilot run with the real sandbox, as far as the booking
python -m evals.tms_contract                                 # does the real sandbox do what our pretend TMS does? Needs TMS_API_KEY
python -m evals.whatsapp_live                                # the real WhatsApp. BLOCKED without credentials

# These two need TEST_DATABASE_URL, an empty throwaway PostgreSQL database:
python -m evals.cluster                                      # three servers, lost answers, one server killed
python -m evals.restore_drill                                # the database is lost and comes back from a backup
```

Every push runs the tests on both databases and in a browser, the pilot run, the languages, the held-out messages, the migrations, the load test, three servers at once, the restore, a container start, proof that production refuses the demo's settings, and scans for secrets and known vulnerabilities ([checks.yml](../.github/workflows/checks.yml)).

## Does the machinery hold?

| Check | Result |
|---|---|
| Unit and integration tests: 961 tests, most of the long lists being one customer message each | 10,499 passed on SQLite (one more needs PostgreSQL), 10,500 on PostgreSQL |
| The desk and the customer's chat in a real browser (Chromium, pretend TMS) | 62 passed |
| **Every message we have, at 25 points of a chat,** and 6,000 random chats (`evals.robust`) | 248,920 answers and 2,429 writes: no crash, no silence, nothing written without a yes, and no wish for the courier that nobody hears of |
| **Can one message keep the server busy?** A test takes every repeated group out of every pattern and lets it read its own words again | None can. Before 25 December 42 of them could, one for minutes |
| **The pilot run:** failed delivery, WhatsApp, answer, yes, one booking, delivery, dashboard, in four languages (pretend TMS and WhatsApp, the delivery is a fixture) | 4 of 4, and 11 of 11 things that go wrong |
| The same with the **real TMS sandbox**, as far as the booking | 4 of 4 |
| **The real TMS sandbox against what our pretend one assumes** | 17 of 17 |
| 8 conversations on the live site, with the real sandbox | 8 right, on 25 December. The day after, the sandbox [could save nothing](pilot-readiness.md#seen-on-the-live-site-26-december-2026-the-tms-could-not-save) |
| 29 more there, about the latest changes and on a busy key, in wording that the agent knew | 29 right. [How long they took](pilot-readiness.md#seen-on-the-live-site-24-december-2026) |
| A real webhook from the TMS, on the live site | Arrived within 20 seconds of a new failed delivery, and was accepted |
| Three servers, 24 customers, every message sent to all three at once, one in eight TMS answers lost, one server killed while booking | Every parcel booked exactly once, every customer greeted once, the TMS's limit kept |
| Database restored from an encrypted backup | Every row the same. A booking and a STOP made after the backup were not forgotten |
| 100 customers booking at once, TMS taking 3 s (pretend TMS, PostgreSQL, a laptop) | Each booked once; replies in 6.6 s, for a look at the parcel and the booking; health check in under 0.1 s |

The last row leaves out the TMS's limit of 30 requests a minute. With `--limit`, 100 customers on one key are a queue: 38 were booked in their first answer, the others first heard "not confirmed yet", and all were booked, once, after 5.7 minutes. It was 3.6 until 25 December. Since then a parcel that had to wait is looked at once more before its booking is sent, because it may have gone back meanwhile, and that look costs a request. Before the changes for a [busy key](../ARCHITECTURE.md#finding-new-failures-within-the-limit) it was 28, and 6.2 minutes.

## Whole conversations

A conversation counts as right only if the TMS's own record is right at the end.

| Written by | Conversations | **Right at first sight** | Now |
|---|---|---|---|
| The brief: its 300 samples | 300 | No first sight: they were read while writing the rules | 300, also with a third of the TMS's answers failing |
| Testers that had not seen our code | 80 | **69** | 239 of the 240, also with a failing TMS |
| The same, stricter | 80 | **59** | |
| The same, after more training | 80 | **74** | |
| The AI agent that wrote the code, reviewing it: every kind | 82 | **70** | All 673, also with a failing TMS |
| The same agent, only what that review showed to be weak; sealed until the fixes were done | 72 | **68**. The code before the fixes: 32 | |
| Only [days and hours that do not suit](#days-and-hours-that-do-not-suit), sealed in the same way | 48 | **36**. The code before: 28 | |
| Every kind again, a day later | 187 | **160** | |
| Only what those 187 showed to be weak, sealed | 124 | **114**. The code before the fixes: 75 | |
| Every kind once more, after all these fixes | 160 | **147** | |
| Two agents that played difficult customers, 26 December: one in English and Hinglish, one in Hindi and Tamil | 90 | **69**, and 29 of those ignored a part or worded it oddly. [What went wrong](#what-the-agents-of-26-december-found) | Every fault they named was replayed |
| A third one, as the contest's judge | 26 | **22** | |

**So expect something like three in four real conversations to end right without help, not all of them.** The last round of every kind got 92%, but its author knew the rules, and real customers do not. Every miss was then fixed and kept as a test, so the last column says only that nothing got worse.

A miss usually costs one more question or a hand-over, because nothing is written without a yes. But 7 of the first 160 did worse: the customer said yes to a summary that was wrong, and it was saved, mostly extra words in the address. That is why addresses had a review of their own.

## What the review of 25 December found

Kinds of messages that the version of the day before often got wrong. Each list was written before the new rules met it:

| Messages | How many | The version before | The new rules, at first sight |
|---|---|---|---|
| A day named last: "not today, not tomorrow, Wednesday" | 72 | 41 | **66** |
| Numbers as people type them: "24", "5 baje", "பத்து மணி" | 129 | 17 | **127** |
| Why nobody opened: "my phone was off", "bell kharab thi" | 74 | 24 | **67** |
| "Leave it with the guard" | 25 | 4 | **22** |
| An address in several messages | 26 | 5 | **26** |
| An address and a day in one message | 66 | 35 | **51** |

These were found last, so there is only a "before" and a "now", and the second is no first sight:

| Messages | How many | Before | Now |
|---|---|---|---|
| "Deliver it", "send my parcel", without a day | 100 | 40 | 100 |
| "Tomorrow, or cancel it" | 68 | 37 | 68 |
| "Not tomorrow, the day after that" | 57 | 16 | 57 |
| An opt-out in new words | 71 | 40 | 68. The other three hear "Reply STOP" |
| "Don't message, just bring it": an opt-out would lose the parcel | 30 | 9 | 30 |
| "Tomorrow before 1 in the afternoon", "tomorrow morning, I leave for work after lunch" | 179 | 80 | 179 |
| "Bring change for 500", "mere paas sirf 500 ka note hai" (I only have a 500 note) | 224 | 0 | 224. Of 95 written after the rules, 67 at first sight |
| "He took my 500 and never gave the change back": a person has to get it | 169 | 11 | 165. Of 86 written after the rules, 59 at first sight |
| "He took my money and did not leave the parcel", 26 December | 50 | 20 | 49. At first sight 42 |
| 30 more of these in four languages, sealed until the rules were done | 30 | 12 | 26. At first sight 19 |
| "Leave it with the guard", when it is booked already and the courier's note is written | 216 | 39 | 216: a person gets it, or a new booking has it in its note |

## What the agents of 26 December found

Seven Claude agents each took one part and tried to break the version that was online: customers in English and Hinglish, customers in Hindi and Tamil, the console, privacy and STOP, the TMS, the front page, and the whole as a judge. They had not written the code. In 4 of the 90 conversations the agent wrote on after "no more messages" in the customer's own words. The other faults below came up when they varied what had gone wrong. All are fixed and kept as tests:

| What they did | What the agent did | Now |
|---|---|---|
| "Tomorrow evening." "Can I return it if it does not fit?" "Yes" | Took the question for a cancellation, and sent the order back | An answer about returns; the day stays |
| "Stop messaging me, I am busy", "stop pannunga" | Asked for the word STOP, and reminded them an hour later | Messages stop. After a hint without an answer, a person decides |
| "Yes, but deliver to my office" | Booked the old address, without a word about the office | Asks for the office's address |
| STOP in one chat, while another chat with the same person had a change on its way to the TMS | That change was still booked | Nothing is sent after a STOP |
| The TMS's answer was lost, and the booking was undone there meanwhile | The second try heard "ok", and we said "booked" | The answer has to show the booking |
| A street, or a phone number said in words ("ninety eight seventy six ...") | Would have reached an AI model, if one were connected | Hidden, or not sent |

Tests: [conversations](../tests/test_questions_and_wishes.py), [the TMS](../tests/test_what_the_tms_really_has.py), [privacy and the web](../tests/test_private_and_public.py).

## Days and hours that do not suit

"Don't come tomorrow, I have an exam." "Anything but Wednesday." "Before 12." "5 baje ke baad mat aana" (do not come after 5). Each names a day or an hour, and none of them is the wish. The version that was online until the evening of 24 December took most of them for one. So the rules for them were written anew, with sentences in four languages, all written before the code met them. Right means that the agent then offers exactly what suits, in its text and on its buttons.

| At first sight | Sentences | The version before | The new rules |
|---|---|---|---|
| A day or a time is refused | 138 | 2 | **89** |
| There is a "no" in it, and they want that day all the same | 111 | **89** | 81 |
| An hour is an edge: before, after, until | 38 | 14 | **33** |
| Whole conversations, sealed until the rules were done | 48 | 28 | **36** |

The second row shows the price: the new rules first took some wishes for a refusal. All these sentences are right now ([days_and_times.txt](../tests/days_and_times.txt)), because the misses were used to correct the rules. So for new wording the last row is the one to trust: **three in four.** A miss usually costs one more question, because the agent reads the day and the time back and books nothing without a yes.

## Single messages

| Messages | Rules alone | With our own reader, **as on the live site** |
|---|---|---|
| 320 held-out ones **at first sight**, in four sets | | **89.8%, 80.0%, 40.6%, 85.0%** right. Nothing written unasked. [The whole report](ai-evaluation.md) |
| The same 320 now | 92.2% | **94.7%**; wrong action offered 2.8% |
| 120 unclear ones, worded to be hard | 52 right | **95 right** |
| 400 more of that kind | 195 right | **351 right** |
| 200 of those at first sight | | **151**, and **158** after more training. The rest came from fixes made after reading the misses |
| 351 questions about ten made-up brand rules | The right rule for 201, a wrong one for 7, none for 143 | |

Read by a Claude agent in place of the AI model, 111 of the 120 came out right. **The AI model the app is set to use (Claude Haiku 5.5) is not measured yet:** the API answers "402 Payment Required", because the account has no credit.

## Each language by itself

The floors in CI stop a change that helps one and hurts another:

| | English | Hinglish | Hindi | Tamil |
|---|---|---|---|---|
| The testers' 240 conversations, after the fixes | 60 of 60 | 60 of 60 | 60 of 60 | 59 of 60 |
| 400 hard messages, meaning understood | 87 of 100 | 90 of 100 | 86 of 100 | 88 of 100 |
| 120 unclear messages, right next step | 19 of 30 | 25 of 30 | 25 of 30 | 26 of 30 |
| Our reader spoke, and was wrong | 4 of 48 | 6 of 62 | 7 of 63 | 1 of 55 |
| A second booking, or a change after one unclear message | 0 | 0 | 0 | 0 |

## How far to trust this

- **AI agents wrote every message.** Real customers will be harder, and no fluent speaker has read the Hindi and Tamil.
- **Our own reader** learned from 13,692 made-up messages, and none from these tests. Claude agents wrote the examples and Claude wrote the tests, so they sound alike. The honest gain of its last training is small: 151 to 158 of 200. [How it works](ai-agent-standards.md#our-own-small-reader).
- **The Claude agent** that stood in for the AI model got exactly what the app would send, and neither the right answers nor our code. But it is a larger model than the app's, so the app's model would score lower.
