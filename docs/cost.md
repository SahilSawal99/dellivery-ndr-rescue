# What a rescue costs

Ritu's question on the kick-off call: "What does it cost per rescued shipment? If it's more than ten rupees I need a story for finance."

**Short answer:** the agent itself costs **Rs 1.23** per rescue on the 300 samples, and about Rs 3 to 6 in a real month with hosting. That is under Rs 10. Adding the desk's time for customers who never reply takes it over Rs 10 unless almost nine in ten customers reply. So the reply rate decides the bill, not the software.

## Measured on the 300 samples

| | |
|---|---|
| Messages we sent | 820, or 2.7 per customer |
| Cases handed to the desk | 21 |
| Rescued (re-attempt booked, not returned) | 97 |
| **Messages only, per rescue** | **Rs 1.23** |
| With desk time, per rescue | Rs 5.01 |

The AI model was off. It would have read at most 18 of the 499 customer messages, for about Rs 0.18 in all, so it hardly changes these figures. Our own reader costs nothing.

## A real month

In the samples 93% of customers reply. Real customers will reply less, and everyone who stays silent goes to the desk after one reminder. For 12,000 failed deliveries a month, hosting included:

| Customers who reply | Rescued | Agent, per rescue | With desk time |
|---|---|---|---|
| 35% (as many as the phone reaches today) | 1,460 | Rs 5.79 | Rs 99 |
| 50% | 2,086 | Rs 4.16 | Rs 54 |
| 70% | 2,920 | Rs 3.06 | Rs 25 |
| 90% | 3,755 | Rs 2.46 | Rs 8 |

Phoning everyone, as today, comes to about Rs 144 per rescue at the same prices, if a call rescued as often as a chat does.

## The story for finance

- The desk time is not new spending. The same 40 people phone every customer today; with the agent they phone only those who did not answer.
- Each return costs the brand Rs 150 to 200, so even the worst row above costs less than the return it avoids.
- The cheapest improvement is a higher reply rate: message sooner, and open in the right language.

## Prices used

| Price | Value | Where it comes from |
|---|---|---|
| One WhatsApp message | Rs 0.145 | [A reseller's price](https://m.aisensy.com/blog/whatsapp-pricing-update-october-2026/). Meta's own is [reported as Rs 0.115](https://www.business-standard.com/world-news/whatsapp-business-pricing-changes-from-today-what-indian-firms-should-know-126100100165_1.html). Since 1 October 2026 [replies are charged too](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing), after 1,000 free ones a month, which we ignore. Before GST |
| Desk time | Rs 3.50 a minute | **Our estimate.** About [Rs 25,600 a month](https://www.payscale.com/research/IN/Job=Call_Center_and_Customer_Service_Executive/Salary/74caa022/Gurgaon) in Gurugram, plus 20%, over 22 days of 7 working hours, rounded up |
| One desk case | 5 minutes | **Our guess.** Ask Fatima |
| One message read by the AI | Rs 0.01 | About 1,000 tokens in and 25 out, at [$0.10 and $0.50 a million](https://openrouter.ai/anthropic/claude-haiku-5.5): $0.0001. A brand's business rules add to it. **Calculated, not measured yet** |
| Hosting | Rs 4,500 a month | [Render](https://render.com/pricing), 1 CPU, and [Neon](https://neon.com/pricing), always on: about $45, rounded up. The pilot runs on free plans |
| Failed deliveries | 12,000 a month | The client's file has 2,000 in 5 days |

Checked on 22 and 23 December 2026. The first four can be changed in the settings (`.env.example`).

## What this does not tell you

- "Rescued" means booked here, because the sandbox does not report deliveries. As soon as the TMS does, the console shows the cost per **delivery**. If 70% of re-attempts succeed (the pilot's target), divide each cost by 0.7.
- The samples stop once an address or payment is fixed, before the customer picks a day. Those are not counted as rescues, which makes the cost look higher than it should.
- Only silent customers reach the desk in the samples. Real ones will also ask for a person, which makes it look lower.
- We do not count rescues the desk makes by phone after a hand-over.

Run it yourself: `python -m evals.cost path/to/sample_conversations.jsonl`. The console shows the same figure live as **Cost per booking**.
