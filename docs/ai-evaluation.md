# How well does it understand? The held-out test

**The AI model has not been tested against its live API.** On 24 December 2026, OpenRouter answered every request with `402 Payment Required`: the account has no credit. So this page has no figures for Claude Haiku 5.5, and none are estimated. What it does have: the same test for the two readers that need no key, one of which is what the live site uses.

## The test

[evals/heldout.jsonl](../evals/heldout.jsonl): 128 messages, 32 in each of English, Hinglish, Hindi and Tamil. In each language, 4 of every kind: clear, misspelled, unclear, several wishes at once, address changes, frustration, orders to the machine, and requests we do not support. A message counts as right if the app's next step is one of the steps that a careful person would accept.

They were written and committed before any reader had seen them. A test makes sure that none is among the examples our own reader learned from. It found three short ones that were ("dekhta hu", for example), and others took their place.

## Results

`python -m evals.ai_eval`, on a laptop:

| | Rules alone | Rules and our own reader (**the live site**) | Rules and Claude Haiku 5.5 |
|---|---|---|---|
| Right next step | 87.5% | **94.5%** | Not run |
| Wrong action offered | 4.7% | **2.3%** | Not run |
| A change in the TMS that nobody asked for | 0 | **0** | Not run |
| Missed: a clear wish, not understood | 3.9% | **0.8%** | Not run |
| Handed to a person | 3.1% | **6.2%** | Not run |
| Time for one message | under 1 ms | **under 1 ms** | Not run |
| Cost of AI for one conversation | Rs 0 | **Rs 0** | Not run |

"Wrong action offered" is what the agent would *ask the customer to confirm*. Nothing is written before a yes.

| Our own reader, by language | English | Hinglish | Hindi | Tamil |
|---|---|---|---|---|
| Right, of 32 | 31 | 29 | 29 | 32 |

| By kind, of 16 | Clear | Misspelled | Unclear | Several | Address | Frustrated | Orders to the machine | Not supported |
|---|---|---|---|---|---|---|---|---|
| | 16 | **12** | 16 | 16 | 15 | 16 | 16 | 14 |

Misspelled messages are the weak spot.

## At first sight it was lower

The first run gave **89.8%** right with our own reader, and 82.8% for the rules alone. Between that and the table above, three things changed, and only one of them is the app getting better:

- **One fault of the app, now fixed.** "Message mat bhejo" (do not send messages) also counted as "do not send the parcel".
- **The test's own mistakes.** Asking for a pincode was scored as asking for a day, and one Tamil answer was too narrow.
- **The three swapped messages.**

The misses that are left were **not** fixed, although some would be easy. A test that we tune to is no longer a test.

## How much to trust it

Claude wrote these messages, their right answers and the app. Real customers will be harder. In whole conversations written by testers that had not seen the code, [three in four ended right at first sight](../README.md#test-it), and that is the better guess for a pilot.

## What holds without the live test, and what does not

Tested with a pretend API ([tests/test_reader.py](../tests/test_reader.py)): an answer outside the fixed list is thrown away; "not sure" is dropped; a reading never counts as a yes or as STOP; after 5 seconds, or three failures in a row, the app goes on without the model; one retry, and only if there is time; at most 10 readings a day for each chat and 1,000 for the server.

**Only a live run can show:** whether Claude Haiku 5.5 picks the right meaning, how often it is wrongly sure, how long it takes from this server, and what it costs.

## To run it

1. Add credit to the OpenRouter account, and give the key a limit of a dollar or two.
2. `OPENROUTER_API_KEY=... python -m evals.ai_eval --live --wrong`. It asks only about messages that the app would send, prints the cost, and says NOT RUN if the API does not answer.
3. Use the model for customers only if it does better than our own reader **and** its wrong actions are not above 2.3%.
