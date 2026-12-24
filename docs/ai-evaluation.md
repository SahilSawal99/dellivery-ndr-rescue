# How well does it understand? The evaluation

**The AI model has not been tested against its live API: BLOCKED.** On 24 December 2026, OpenRouter answered every request with `402 Payment Required`: the account has no credit. We asked again in the evening, with the same answer. So this page has no figures for Claude Haiku 5.5, and none are estimated. What it does have: the same test for the two readers that need no key, one of which is what the live site uses.

## The test

320 messages, 80 in each of English, Hinglish, Hindi and Tamil. Each was written with its right answers and committed **before any reader had seen it**. A message counts as right if the app's next step is one that a careful person would accept.

| Set | Messages | Kinds, 4 of each per language |
|---|---|---|
| [1](../evals/heldout.jsonl) | 128 | clear, misspelled, unclear, several wishes at once, address changes, frustration, orders to the machine, requests we do not support |
| [2](../evals/heldout2.jsonl) | 80 | half sentences, contradictions, refusals, small talk, speech that a phone wrote down wrongly |
| [3](../evals/heldout3.jsonl) | 32 | contradictions and wrongly written speech again, to measure the fix that set 2 led to |
| [4](../evals/heldout4.jsonl) | 80 | insults, misspellings, half sentences, contradictions, wrongly written speech; written for the second audit |

A test makes sure that none of them is among the examples our own reader learned from.

## At first sight

This is the honest figure for messages the app has never met. Our own reader, as on the live site:

| | Set 1 | Set 2 | Set 3 | Set 4 |
|---|---|---|---|---|
| Right next step | **89.8%** | **80.0%** | **40.6%** | **85.0%** |
| Wrong action offered | 3.9% | 11.2% | 21.9% | 3.8% |
| A change in the TMS that nobody asked for | 0 | 0 | 0 | 0 |

Set 3 holds only the two hardest kinds, and was run before the fix for them. Set 4 by language: English 16, Hinglish 17, Hindi 16 and Tamil 19 of 20. The rules alone got 80.0% of it. "Wrong action offered" is what the agent would *ask the customer to confirm*. Nothing is written before a yes.

## Now

`python -m evals.ai_eval`, all 320 messages, on a laptop. These are **no longer first sights**: the faults below were found with these messages. The last rise, from 92.5% to 94.1%, came from rules written for [other conversations](testing.md#whole-conversations), but we read every answer that changed.

| | Rules alone | Rules and our own reader (**the live site**) | Rules and Claude Haiku 5.5 |
|---|---|---|---|
| Right next step | 91.2% | **94.1%** | Not run |
| Right intent, whatever it then asked | 94.7% | **97.2%** | Not run |
| Wrong action offered | 2.5% | **2.8%** | Not run |
| False positive: began something when nothing was asked | 2.6% | **2.6%** | Not run |
| False claim: said "done" when it was not | 0 | **0** | Not run |
| A change in the TMS that nobody asked for | 0 | **0** | Not run |
| Missed: a clear wish, not understood | 3.4% | **0.3%** | Not run |
| Handed to a person | 1.2% | **2.5%** | Not run |
| Time for one message: average, and the slowest 1 in 20 | 0.6 ms, 1.3 ms | **0.8 ms, 1.6 ms** | Not run |
| Cost of AI for one conversation | Rs 0 | **Rs 0** | Not run |

| Our own reader, by language | English | Hinglish | Hindi | Tamil |
|---|---|---|---|---|
| Right, of 80 | 76 | 75 | 72 | 78 |

Weakest kinds: misspelled (27 of 32), small talk that names a day (14 of 16), wrongly written speech (42 of 48). The reader finds more, and is sometimes wrong where the rules had only said that they did not understand: that is why it offers slightly more wrong actions than the rules alone.

## Is it as sure as it is right?

When our own reader spoke, how sure it said it was, and how often it was right:

| It said | Readings | Sure, on average | Right |
|---|---|---|---|
| below 60% | 8 | 55% | 62% |
| 60 to 80% | 10 | 69% | 90% |
| 80 to 95% | 6 | 88% | 83% |
| above 95% | 7 | 97% | 100% |

So it does not claim much more than it can do. But these are 31 readings in all: enough to see that nothing is badly wrong, not to trust a single row.

## What the test found

Faults of the app, fixed, each with a test in [tests/test_ai_safety.py](../tests/test_ai_safety.py) or [tests/test_ai_eval.py](../tests/test_ai_eval.py):

- **The last word did not count for paying and returning.** "I'll pay online, no, leave it cash" was offered online payment. Contradictions in set 3 went from 8 to 15 of 16, and to 16 after the next one.
- "Cash at the **door**" was read as part of an address, and the correction before it was lost.
- Words that voice typing splits ("to morrow", "दो पहर") were not understood.
- "Message mat bhejo" (do not send messages) also counted as "do not send the parcel".
- An outcome of a write that the code did not know would have counted as a success. Now only a plain yes from the TMS does.

- **"STOP" beside an insult** was not obeyed. Found with set 4.

Faults of the test, corrected: asking for a pincode was scored as asking for a day; one Tamil answer was too narrow; four answers in set 3 expected a Friday that is outside the three days we can book; three messages of set 1 were also training examples and were swapped. In set 4, four messages that are only an insult did not accept closing the chat politely, which the brief's own samples do. The first figure above is from before that correction.

The other misses were **not** fixed, although some would be easy. A test that we tune to is no longer a test. For example: "kal ka match kisne jeeta" (who won yesterday's match), in Hindi letters, is still answered with "what time tomorrow?".

## When it is not sure

1. Rules first. If they find no meaning, or words that do not fit, our own reader is asked. It answers only above a chance of 50%, and needs 60% to doubt what the rules found.
2. Below that, the customer is asked again. After three messages without progress, a person takes over.
3. A reading never counts as a yes or as STOP. Every change is read back to the customer first, and needs a yes with nothing else in it.
4. `test_a_reader_that_is_always_wrong…` plays every message with a reader that is wrong every time, and fully sure of it: no write that was not asked for, no false claim.

## How much to trust it

Claude wrote these messages, their right answers and the app. Real customers will be harder. In whole conversations written by testers that had not seen the code, [three in four ended right at first sight](testing.md#whole-conversations), and that is the better guess for a pilot.

## What only a live run can show

Whether Claude Haiku 5.5 picks the right meaning, how often it is wrongly sure, how long it takes from this server, and what it costs. Around it, tested with a pretend API ([tests/test_reader.py](../tests/test_reader.py)): an answer outside the fixed list is thrown away; after 5 seconds, or three failures in a row, the app goes on without the model; one retry, only if there is time; at most 10 readings a day for each chat and 1,000 for the server.

1. Add credit to the OpenRouter account, and give the key a limit of a dollar or two.
2. `OPENROUTER_API_KEY=... python -m evals.ai_eval --live --wrong`. It asks only about messages that the app would send, prints the cost, and says NOT RUN if the API does not answer.
3. Use the model for customers only if it does better than our own reader **and** its wrong actions are not above 2.8%.
