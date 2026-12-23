# Running it

## Is it working?

| Look at | It tells you |
|---|---|
| `/health` | The server is up. Render restarts it when this fails |
| `/ready` | The database answers and no TMS write has been stuck for over an hour. Otherwise 503, with the reason. It also says whether the AI reader is on, off or paused, and whether new failures are being contacted (`outreach`: on, off, or limit reached). 503 too when none could be read for over an hour |
| [The uptime check](../.github/workflows/uptime.yml) | Asks the live `/ready` every 3 hours. GitHub emails the owner when it fails |
| The console | **Needs a person** should not keep growing |

## Someone reports a problem

An error on screen ends with "Reference: 3f2a…". Search the Render log for it: every log line of that request has it as `request_id`. Logs never hold phone numbers, emails, keys, chat links or the text of database errors.

| Problem | What to do |
|---|---|
| Customers are told "not confirmed yet" | The TMS is slow or down. Nothing to do: saved writes are retried with the same key. Do **not** book again by hand |
| `/ready` says writes are stuck | Look in the log for `TMS write ... not confirmed`. If the TMS is back and they stay, ask the TMS team about those AWBs |
| `/ready` says the database does not answer | Check Neon's status and its monthly hours |
| A bad version went live | Render, Events, **Rollback** to the one before. Then fix it on GitHub |
| A password leaked | Change `OPS_PASSWORD` or `OPS_USERS` on Render. Everyone using the old one is signed out |
| `/ready` says the AI reader is paused | Customers still get answers, from the rules and our own reader. Search the log for `AI reading failed`: 401 is a wrong key, 402 no credit, 403 the key's limit, 503 no provider that stores nothing. It tries again by itself every 5 minutes |
| `/ready` says `limit reached` | `MAX_AUTO_CONTACTS` customers have been written to. That protects a demo; raise it for a pilot |
| The AI misunderstands people | Nothing is booked without their yes, and the timeline shows what it read. "Read by AI" is the AI model; `AI_READINGS_PER_DAY=0` switches it off. "Read by our own reader" is the one inside the server: [teach it](#teaching-our-own-reader) |
| Customers keep asking something the agent cannot answer | Add a business rule on the **Brands** page (below) |
| The agent says something wrong | Take over in the console. Add the customer's words to `tests/test_wording.py`, then fix the rule |

## A brand's business rules

On the **Brands** page, choose **Edit**, then **Add a rule**.

1. **Words to look for:** one way of asking on each line, in each language that customers use: `size change`, `size chhota hai`, `साइज़ बदलना`. Short lines find more. Spelling mistakes are accepted.
2. **The agent answers:** the exact words. Add Hindi and Tamil under **The answer in other languages**, or everyone gets the English.
3. Tick **Then pass it to a person** when somebody has to do something about it.
4. Type a customer's question under **Try it before you save**, then **Save**. It counts from the next message.

The timeline says "Answered with a business rule" each time one is used.

## Teaching our own reader

1. Add messages to `evals/examples/<language>.txt`, one on each line: `meaning|day|slot|message`. **Never a real customer's name, number or address:** the files are public.
2. In a separate environment: `pip install scikit-learn==1.10.0`, then `python -m evals.train_reader`.
3. Run `python -m evals.unseen`, `python -m evals.unclear` and `pytest`. Keep the new version only if it does better. Never copy a message from those two tests into the examples: the test would then prove nothing.

A test fails if the examples have changed and the reader was not trained again.

## People

`OPS_USERS=fatima=a-long-password,ritu=another-long-one` gives each person a login. The timeline then shows "by fatima" beside what they did. `OPS_PASSWORD` is the shared login; with real customers, leave it empty.

## Personal data

After `RETENTION_DAYS` (90) without activity, a conversation's messages, name, address and TMS key are deleted. Its outcome stays, so the metrics do not change. An opted-out number is kept for ever, but only as a keyed hash. **Do not change `APP_SECRET`** once real customers have opted out: their hashes would no longer match.

With the AI reader on, unclear messages leave this server, with the customer's name, street, phone, email and UPI ID hidden. The providers may not store them. [What it sees, and what hiding cannot catch](../ARCHITECTURE.md#the-ai-that-reads-unclear-messages).

## Changing the tables

```bash
alembic revision --autogenerate -m "what changed"   # then read what it wrote
```

The server applies it when it starts. The checks on GitHub prove that every migration goes up, matches the code, and comes back down.

## Updating dependencies

Edit `requirements.in`, then:

```bash
docker run --rm -v "$PWD":/app -w /app python:3.13-slim sh -c "pip -q install -r requirements.in && pip freeze > requirements.txt"
```

## Limits to know about

- **One server.** The locks and rate limiters live in its memory. During a deploy two overlap for a moment; the background jobs take turns through a database lock.
- **Backups.** Neon's free plan can go back 6 hours. Real customers need a paid plan, or a nightly `pg_dump` kept elsewhere.
- **The TMS allows 30 requests a minute.** That, not this server, limits how many customers can be handled at once.
