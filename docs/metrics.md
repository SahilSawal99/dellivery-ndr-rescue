# What each figure means

For Ritu's team and whoever reports to a brand. Everything is counted from the database, for the days, the brand and the view chosen on the dashboard. A parcel belongs to **the day it came to us**, in India's time, not to the day it was delivered. The code is [figures.py](../app/figures.py).

## The one that counts

**Verified deliveries recovered** (`delivered`): failed parcels that the TMS itself later reported as delivered.

> No verified delivery exists yet. The sandbox never reports one, so on the live site this figure is 0 in **Pilot** and **Tests**. The deliveries under **Sample** are made up.

Three figures that sound alike and are not:

| | Counts | Proof |
|---|---|---|
| **Booked** (`rescued`; the name is older than this page) | Parcels with a new attempt that the TMS accepted, and that were not sent back. One cancelled later in the TMS no longer counts | The TMS accepted it. **It is not a delivery** |
| **Delivered** (`delivered`) | Parcels that the TMS reports as delivered | The TMS reported it |
| **Settled** (`resolved`) | Chats that came to an end: booked, returned, or closed by a person | Our own count |

And `delivered` says that the parcel arrived, not that it arrived *because of us*. Some would have been delivered anyway. That needs the share from before the agent (`PILOT_BASELINE_PERCENT`), measured by Dellivery. Without it, the pilot page makes no comparison.

## Now

The row at the top. About this moment, so the chosen days do not count.

| Figure | Means |
|---|---|
| Open (`pending`) | Not finished: with the agent, waiting for a person, or with a person |
| Need a person (`needs_desk`) | Waiting, and nobody has taken them |
| Urgent (`urgent`) | Of those, the ones marked urgent |
| At risk (`at_risk`) | Of those, the ones with three quarters of the allowed time gone, or all of it |
| Replied (`replied`) | Customers who have written to us, ever |
| With the agent, with people (`with_agent`, `with_people`) | Who has the open ones |
| Booked, delivered | The parcel's state now, as the TMS last told us. **Booked** here is lower than below: a parcel that has moved on is no longer "booked" |

## Results

Percentages are of the customers **contacted**, unless it says something else.

| Figure | How it is counted | How we know |
|---|---|---|
| Received (`received`) | Failed deliveries that became a conversation | Counted |
| Contacted (`contacted`) | At least one message from the agent | Counted. That it arrived is known only on WhatsApp |
| Replied (`replied`) | The customer wrote at least once | Counted |
| Settled by the agent alone (`agent_resolved`) | Settled, and never with a person | Counted |
| Handed to a person (`handed_to_desk`) | Was with the desk at least once | Counted |
| Re-attempts booked (`reattempts_booked`) | Every parcel with a booking the TMS accepted, also if it was sent back later. So it is never lower than **Booked** | Confirmed by the TMS |
| Sent back at the customer's wish (`returned`) | Returns that the TMS accepted | Confirmed by the TMS |
| Contacted within 30 minutes (`speed`) | From the failed attempt to our first message. On WhatsApp, when it was sent. Failures from before we were switched on are left out | The first time is the TMS's |
| Time to an outcome (`average_minutes_to_resolve`, `median_minutes_to_resolve`) | From when the parcel came to us until the chat was settled. **Not** until the delivery | Counted |
| Time to a delivery (`recovery.median_hours`) | From the failed attempt until the TMS's delivery | Reported by the TMS |
| Agent alone, with a person (`recovery`) | Customers, bookings and deliveries, split by whether a person ever had the case | As above |
| Answered in time (`desk.on_time_percent`) | Of the cases that came to the desk, those that a person took within `DESK_SLA_MINUTES`. The customer's latest case counts | Counted. The 60 minutes are our assumption |
| Changes refused, expired or given up (`tms_writes`) | Per change, not per parcel | Counted |
| Integration failures (`integration_failures`) | Changes that the TMS refused, that expired or were given up, of all whose end is known; and WhatsApp messages that did not arrive, of all sent. What a customer replaced with another wish is no failure. How often single calls failed is on the System page and in the daily report | Counted |
| WhatsApp not delivered (`whatsapp`) | Of all messages that went to WhatsApp | Reported by Meta |

## Money

**All costs are estimates**: our counts, times the prices in the settings. [Where the prices come from](cost.md).

| Figure | How it is counted |
|---|---|
| Cost per booking (`cost`) | Messages, AI readings, and with desk time also five minutes for each case, divided by **booked** |
| Cost per delivery (`cost_per_delivered`) | The same cost, divided by **delivered**. Empty until there is one |
| What the costs are made of (`messages_sent`, `ai_readings`) | Every message from us, the agent's and the desk's, and every message that the AI model read |
| AI cost per customer (`ai_cost_usd`) | The exception: what the provider charged for answered calls. 0 today, because no model is connected |

## The charts, and the cases behind them

Every part of a chart can be clicked, and then the list beside it shows exactly the cases that were counted there. Both are made from the same list of cases ([charts.py](../app/charts.py)), and a test compares every number of every chart with its list. Several clicks have to fit together: "Plum" and "Still open" shows the open cases of Plum. The charts themselves keep showing everything.

In the bars, each case has one colour, for where it stands now:

| Colour | Means |
|---|---|
| Delivered | The TMS reported the delivery |
| Booked | The TMS has a new day, and nothing went wrong since. **Not a delivery** |
| Sent back | The return was accepted, or the parcel went back |
| Still open | With the agent, waiting for a person, or with a person |
| Ended, no delivery | Nobody answered, they want no messages, a person closed it without a booking, or the new attempt failed too |

So **Booked** here is lower than the figure **Booked again** above, which also counts the bookings that were delivered since.

| Chart | How it is counted |
|---|---|
| Cases by day | By the day the parcel came to us, in India. From 46 days on, by week from Monday to Sunday |
| How fast they answer | From our first message to their first answer. "None" is no answer yet, also after a minute |
| When they first answer | The first answer only, by weekday and two hours, in India |
| Results by | The groups below, the 12 largest |

**What stands out** says only what the numbers carry. The time to an answer and the silent customers need 20 cases. A reason, language, brand or city is named when it has 20 settled cases, is 10 points better or worse than all others together, and the difference is larger than 2.6 standard errors. At most the worst and the best are named. It is a hint where to look, not a proof of the cause.

**Cases in short.** The few sentences about each case are put together from what is stored ([summary.py](../app/summary.py)), not written by an AI model. They can leave something out, but they cannot make anything up. "Confirmed" means that the TMS said so.

## By reason, language, brand, city and pincode

The same counts in groups. Cities and pincodes show the 12 with the most customers. A pincode is deleted with the address, so older parcels move to "Not known".

**By courier: not possible.** The TMS names no courier in any of the 2,000 events we read. This needs a new field from Dellivery's TMS team.

## Which view

| View | Who is in it |
|---|---|
| **Pilot** | The customers in the TMS that the server is connected to. On the demo, that is the sandbox: they are not real, and nobody answers |
| **Tests** | Chats from **Try as a customer** and from the contest's test hooks |
| **Sample** | Two weeks of made-up customers, only on the demo. Never quote these |

A few customers make a percentage jump. Below about 50 results, look at the numbers and not at the percent.
