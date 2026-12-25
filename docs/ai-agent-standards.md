# Checked against two guides for AI agents

The two guides are OpenAI's [A practical guide to building agents](https://openai.com/business/guides-and-resources/a-practical-guide-to-building-ai-agents/) and the ten "Steps to Building Production AI Agents" by Aakash Gupta and Tyler Fisk. This page says what we follow, what we left out, and why.

One thing first: **no language model runs on the live site today**, because the account for it has no credit. There, unclear messages are read by our own small reader, inside the server. Everything below that needs a language model is built and tested, and starts when `OPENROUTER_API_KEY` is set.

## The ten steps

| Step | In this project | Left out, and why |
|---|---|---|
| **1. An agent builder** | The **Brands** page. The desk writes a brand's business rules and notes; one template turns them into the system prompt, which can be read and tried before saving | No AI writes the prompts. A person at the brand has to answer for them |
| **2. One job for each part** | Understanding (`understand.py`, `when.py`, `reader.py`), deciding (`agent.py`) and speaking (`replies.py`) are separate | No second AI for the wording: replies are fixed sentences |
| **3. Discovery first** | [discovery.md](discovery.md) was written from the client's file and calls before the code | |
| **4. Let AI check AI** | A separate Claude agent read 84 unclear messages with the new prompt, without the answers. The app's own code scored it: 102 of 120, against 101 with the prompt before | It is a check we run by hand, not a loop that rewrites the prompt. Such a loop would fit the prompt to our tests |
| **5. Knowledge in layers** | First the brand's own rules, then seven fixed facts about the service, then "I did not understand" and a person | No web search. A page on the web is not the brand's promise |
| **6. XML sections** | The prompt has `<role>`, `<context>`, `<instructions>`, `<requests>`, `<questions>`, `<business_rules>`, `<notes_from_the_brand>` and `<criteria>` ([reader.py](../app/reader.py)) | No worked examples in it. None has been shown to help yet |
| **7. A person in the loop** | The customer says yes before every write. The desk gets the case when the agent should not go on (below) | The desk does not approve each reply. They are fixed sentences, and a customer is waiting |
| **8. A chain of steps** | Rules, business rules, a reader, a decision, the customer's yes, the write, then a check of what the TMS answered | The chain is code, not AI agents calling each other. It gives the same result every time |
| **9. Temperature by role** | The model picks from a fixed list, so there is little to vary | Temperature itself is not set: the model we chose accepts only its default |
| **10. The real cost** | Rs 1.23 per rescue on the samples, Rs 5.01 with desk time. Phoning everyone comes to about Rs 144 ([cost.md](cost.md)) | Hours saved in practice are unknown until a pilot |

## OpenAI's guide

**One agent, not several.** The guide says to add agents only when one cannot follow its instructions or picks wrong tools. This one has a short list of tasks.

**Tests first, then the smallest model that passes.** The tests exist. The model that the app is set to use, Claude Haiku 5.5, still has to pass them.

### Tools, and how risky each is

| What the agent can do | Risk | What has to happen first |
|---|---|---|
| Look up a shipment or a pincode | Low | Nothing |
| Book a new day | Medium | The customer's clear yes to that day and time |
| Change to online payment | Medium | Their clear yes. A brand can switch it off |
| Change the address | High | Their clear yes, and a pincode that we deliver to. A brand can have the desk do it instead |
| Send the parcel back | High | Their clear yes. A brand can have the desk do it instead |
| Stop all messages | High, final | Their own words, such as STOP. Never what an AI made of them |

### Guardrails, in layers

| Layer | How |
|---|---|
| Off-topic messages | Answered with one sentence, then our open question again |
| Tricks in a message ("ignore your instructions") | Orders to a machine are recognised in four languages and never reach the model; the timeline says "Suspicious message". It gave no false alarm on our 9,385 ordinary messages. If one gets through, the model can only choose from a list, and the choice only leads to a question. A test tries every choice at every stage of a chat |
| A guess | Our own reader speaks only when at least 50% sure. The model has to say whether it is sure, and a "no" is dropped. Then the question is asked again. **How well the model judges itself is not measured yet:** no credit |
| Personal data | Hidden before a message goes to the model. Messages that may hold an address or an illness are not sent |
| Promises about money | No such sentence exists. The Brands page refuses one, and warns the desk |
| Links and phone numbers in a brand's answer | Refused, so that customers can tell a fake message |
| Limits | On message length, requests, and AI readings for each chat and each day |
| Output | Anything that is not on the list is thrown away |

### When a person takes over

- Three messages in a row that got us no further.
- None of the days that we can offer suits them.
- The customer asks for a person, or reports damage or a rude courier.
- They write after the booked time has passed, or want the parcel after sending it back.
- A business rule says "Then pass it to a person".
- One reminder without an answer.

Each case has a reason, an owner and a clock ([operations.md](operations.md#cases-for-a-person)).

## How a business rule is found

A rule has words to look for, such as "size change", and the answer. Rare words count more than common ones, and small spelling mistakes are accepted. The best line has to be at least three quarters present in the message. The answer is then sent exactly as the brand wrote it.

This is retrieval without generation: the agent finds text, and never rewrites it. With a language model connected, the same rules are also in its prompt, so it can pick one when the customer uses other words.

Measured on 347 questions about ten typical shop rules, all written by agents that had not seen the code: **the right rule for 198, a wrong one for 7, none for 142.** With none, the customer hears that the agent did not understand, and after three times a person takes over. A rule finds more when it lists more ways to ask.

## Our own small reader

[own_reader.py](../app/own_reader.py) adds up what each piece of a word speaks for. It learned from 13,692 made-up messages in four languages ([evals/examples](../evals/examples)), written by Claude agents. It needs no key, costs nothing, takes under a millisecond, and no message leaves the server. It answers only when it is at least 50% sure. In Hindi and Tamil it also compares words by how they sound, so different spellings of one word look alike. When it is at least 60% sure, it may also question what a rule found.

| Messages that were not in its training | Rules alone | With our reader | Our reader spoke | and was wrong |
|---|---|---|---|---|
| 400, worded to be hard | 153 right | **349 right** | 215 times | 12 times |
| 120 older ones, also hard | 31 right | **87 right** | 69 times | 7 times |

**Read these numbers with care.** Some misses among the 400 were read and led to fixes. At first sight, a fresh 200 went from 151 to 158 with the new training. Claude agents wrote the examples, and Claude also wrote the tests. They worked apart, but they sound alike. Real customers will be harder. A wrong reading leads to a wrong question, never to a booking: that takes the customer's yes.

To train it again, see [operations.md](operations.md#teaching-our-own-reader).
