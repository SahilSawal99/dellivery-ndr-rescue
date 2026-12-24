# Is it ready for a pilot?

24 December 2026. For Dellivery: Ritu (operations), Karan (TMS) and Fatima (legal).

**Not yet.** The software does its part: a failed delivery becomes a conversation, a clear yes becomes exactly one booking, and nothing is called delivered before the TMS says so. But three things it depends on have never been tried for real, and they need an account or a decision that this project cannot make. That all tests pass does not change this.

## The result

| Area | Status |
|---|---|
| AI model tested against live API | **BLOCKED** |
| WhatsApp real integration | **BLOCKED** |
| TMS integration | **PASS** with the sandbox. The production TMS was never tried |
| Customer deletion | **PASS** |
| Chat-link security | **PASS** |
| Delivery verification | **BLOCKED**. Tested with fixtures only |
| Multi-server reliability | **PASS**, with three servers and a pretend TMS |
| Security checks | **PASS** for the automatic ones. An outside test is **missing** |
| Desk's work in a real browser | **PASS**, Chromium, with a pretend TMS |
| Somebody else changes our booking in the TMS | **PASS** with a pretend TMS. The sandbox cannot show it |
| Regression tests | **PASS** |
| Production pilot readiness | **NOT READY** |

## What is blocked, and who can clear it

| | What is missing | Who | Then |
|---|---|---|---|
| **AI model** | Credit on the OpenRouter account. Today it answers "402 Payment Required" | Whoever owns the account | `python -m evals.ai_eval --live`, a few minutes. Until then, unclear messages are read by our own small reader, which needs no account. **A pilot can start without the model** |
| **WhatsApp** | A business account that Meta has verified, a number, its token and app secret, and 20 approved templates | Dellivery, with Meta. Verification takes days | [The steps](whatsapp.md). Start with your own phone |
| **Delivery result** | The sandbox never says "out for delivery" or "delivered", so we have guessed those words | Karan's team: the exact words, and one test parcel that is really delivered | One look at the timeline. If the words differ, one line in the code |

## Before the first real customer

1. The WhatsApp and delivery points above.
2. Legal's answer on WhatsApp, and on the AI provider if it is used.
3. A second server and database for production. The public demo must never see real customers. [The checklist](security-and-privacy.md#before-the-first-real-customer).
4. Somebody who speaks Hindi, and somebody who speaks Tamil, reads our messages. An AI wrote them.
5. Nightly backups. The free database can go back only 6 hours.
6. A security test by an outside firm. [What it should try](security-and-privacy.md#what-an-outside-tester-should-try).
7. **Today's figure:** of 100 failed parcels, how many are delivered in the end without the agent? Nobody has given it to us, and without it no pilot can show that the agent helps.

## How we would start

One brand, a person at the desk all day, and 50 customers to begin with:

| Setting | For |
|---|---|
| `PILOT_BRAND` | The one brand whose customers are contacted, written as in the TMS |
| `MAX_AUTO_CONTACTS=50` | How many are contacted **in all**, not for each day. Raise it by hand. Nothing in the app raises it, however good the results are |
| `PILOT_BASELINE_PERCENT` | Today's figure from point 7. Empty: the pilot's report makes no comparison |

Watch for a week, on **System**, under **The pilot with real customers**:

| Look at | Stop if |
|---|---|
| Bookings the customer did not want | There is one. Ask ten customers a day by phone. **Reported, it stops the agent by itself** |
| Customers written to after STOP, wrong messages, data seen by the wrong person | There is one. The same |
| Handed to a person | More than 4 in 10. In our tests about 1 in 4 conversations did not end right by itself |
| Contacted within 30 minutes | Fewer than 9 in 10 |
| Really delivered, of those contacted | It is no better than today's figure |

**To stop at once:** **System**, then **Pause the agent**. No restart is needed. [What stops and what goes on](operations.md#stopping-the-agent). It goes on only after an admin has written down what was found about each serious incident.

## Seen on the live site, 24 December 2026

The version of commit `9854255`, after all checks on GitHub had passed:

- **The live check with the real sandbox: 8 of 8, three times in a row.** The run before those three stopped with one "502 Bad Gateway" from Render, seconds after the new version had gone live. We think that was the switch between versions: it did not come back, 60 of 60 health checks answered, and the server uses 119 MB of its 512. We cannot see Render's side, so this is not proven. A customer's page asks again after such an error and never claims that something was booked.
- **In a browser:** a customer booked, changed the time, said yes, and asked for a person. The desk took the case, wrote a note, ended it with a result, and ended the link. The customer's page then said that the link had ended.

**The version after the audit** (commit with "44 tests in a real browser", the same day): the live check again 8 of 8, and `evals.pilot --sandbox` 4 of 4. In a browser: the dashboard with what waits now, a customer who pressed **Talk to a person** and came to the desk as urgent, and the public login, which was refused when it tried to pause the agent.

## The evidence

| Claim | Where |
|---|---|
| The whole flow, in four languages, and 11 things that go wrong | [integration-tests.md](integration-tests.md), `python -m evals.pilot` |
| How well it understands | [ai-evaluation.md](ai-evaluation.md) |
| Links, deletion, logins, secrets | [security-and-privacy.md](security-and-privacy.md) |
| Backup, restore and rollback | [operations.md](operations.md#backups), [deployment.md](deployment.md#going-back-to-an-earlier-version) |
| Every push is checked | [checks.yml](../.github/workflows/checks.yml) |
