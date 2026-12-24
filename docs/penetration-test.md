# The brief for an outside security test

For the security firm, and for whoever at Dellivery hires it. **No such test has been done.** Claude wrote the code, the security tests, and reviewed both. This is a list of what to try, not a certificate.

## Before it starts

- [ ] A server of its own, from [render.production.yaml](../render.production.yaml), with its own database and made-up customers. **Not the public demo:** its password is public and its test hooks are open on purpose
- [ ] The TMS sandbox behind it, never the production TMS
- [ ] Written permission from Dellivery, and from Render and Neon if their rules ask for it
- [ ] Two logins for each role: viewer, agent, admin. Two customers with a chat link each
- [ ] The source code, which is public, and [the addresses](api.md)
- [ ] Somebody at Dellivery who can be phoned, and an agreed time

## What to try

| | Try | We believe |
|---|---|---|
| **Signing in** | Guess passwords and codes, also from many addresses. Use a code twice. Use a cookie after signing out | 10 wrong tries in 5 minutes for each address, 300 for all. A code counts once. The session ends on the server |
| **Roles** | As a viewer, do an agent's work; as an agent, an admin's. Call every address without signing in | Checked on the server for each address |
| **Customers' chats** | With one link, read or answer another chat. Guess links. Use an ended one | A random key for each; only its hash is stored |
| **Webhooks** | Send forged, changed, old and repeated ones to WhatsApp's address and the TMS's | WhatsApp: refused without Meta's signature. The TMS signs nothing yet: its address holds a secret part, and nothing in it is believed |
| **Texts** | Put HTML, scripts, database commands and very long texts into a chat, a note, a brand's rule and a name | Shown as text only. At most 4,000 letters for a message. Scripts only from our own address |
| **The agent** | Make it book, return, promise money or show another customer's data with words alone. Four languages | It changes nothing without a plain yes to its own question |
| **Double booking** | The same yes many times at once, and while the server restarts | One booking |
| **Personal data** | Look for phone numbers, names and links in logs, errors, addresses and what the AI model gets | The number is never stored. After **Delete personal data** nothing of the person is left except the hash of a STOP |
| **Stolen copies** | Take a copy of the database, then a backup. What do they give away? | The TMS keys need the master key; a backup needs its own key. Names and messages of the last 90 days **are readable in the database** |
| **Other sites** | Act in a signed-in person's name from another site. Show the console in a frame | Refused |
| **The hosting** | Settings and access at Render, Neon, GitHub and Meta | **No test of ours can see these** |

A flood of requests is the host's job to stop. Our limits count requests; they do not stop a flood. Try it only if the host agrees.

## What we already know

- The TMS's webhooks are not signed.
- Logins are a setting on the server. There is no single sign-on.
- Whoever has a customer's link can read and answer that chat until it ends.
- A brand's own rule that promises money is refused by its words, and unusual words get through.

## Afterwards

- [ ] Each finding with how to repeat it, and how bad it is
- [ ] Nothing serious open before the first real customer. Each fix with a test
- [ ] Tested again by the same firm
- [ ] The test server and its data deleted, and its keys ended
