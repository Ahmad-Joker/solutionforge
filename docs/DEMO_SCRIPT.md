# Demo scripts

## One-minute tour of the public demo (no sign-up)

Open the live demo and click **Try the demo**. The API signs you in, server-side, as a
shared guest that is a **VIEWER** of a pre-seeded organization, *Acme Retail (public
demo)*. There is no demo password anywhere: the web server asks the API for a guest session
and keeps the tokens in httpOnly cookies.

| Time | Do | Say |
|---|---|---|
| 0:00–0:15 | **Approvals** | "A late-order workflow wants to issue a goodwill refund and email the customer. Both wait for a human." Click **Approve**: "Refused. The guest is read-only, and the API says so." |
| 0:15–0:30 | **Executions** → open a *waiting* one | "The timeline: order lookup, CRM lookup, PII redaction, routing, then it stops at the approval step." |
| 0:30–0:45 | **Evaluation** | "An evaluation run of the same workflow against its dataset, with pass rate and per-case failures." |
| 0:45–1:00 | **Audit log** | "Every action is recorded, including the seeding itself and the guest's sign-in." |

**How read-only is enforced (if asked).** Two independent layers. The guest's role is
VIEWER, which holds only read permissions. On top of that, the API refuses any non-GET
request from the guest before the route runs. `tests/security/test_demo_guest.py` walks
every write route in the OpenAPI schema and asserts 403 and that nothing in the database
changed. The guest also gets two extra *read* permissions (audit log, usage) so those pages
can be shown; a test pins that set to reads only. Guest sign-ins are rate-limited per IP
(10 per 10 minutes) and globally (600 per hour).

**Turning it on or off.** `SF_DEMO_ENABLED=true` on both Render services (set in
`render.yaml`); it is off by default. On every API start the demo organization is created
or repaired (the guest is reset to VIEWER), and the live executions are restarted when none
is still waiting, so expired approvals are replaced.

## Two-minute assistant demo

**Setup, before the demo.**

- Stack running (`docker compose up --build --wait`, or `scripts/e2e_server.py` + `npm start`).
- Signed in, organization created.
- **Assistant → Load demo content** clicked, then a short wait while 20 documents index.
  Check this under **Knowledge**.
- The model selector shows the model you'll use. With no API key that's
  `fixture:policy-v1`, and you should **say so out loud**: it is a rule-based test policy,
  not a language model. With a key, use `anthropic:claude-haiku-5-5`.

| Time | Do | Say |
|---|---|---|
| 0:00–0:15 | Show the Assistant page | "Support assistant for a fictional home-services company. It answers from the company's documents, checks tickets, and can draft tickets, but it can't open one without a person." |
| 0:15–0:40 | Ask: *How many days do I have to ask for a refund?* Open **Sources** and **Tool activity** | "The model called `search_documents` through Claude's native tool use. The answer cites `HP-POL-02#…`, and the server checked that this chunk was actually retrieved in this run. Fabricated IDs are stripped." |
| 0:40–0:55 | Ask: *What's the status of ticket T-1A2B3C4D?* | "Different tool: `get_ticket_status`. Arguments are validated in code, and the lookup is scoped to this organization." |
| 0:55–1:25 | Ask: *Please open a ticket: my kitchen tap has been dripping since Monday.* Show the amber draft card. Edit the subject, **Save**, then **Approve** | "The model can only create a *draft*. Approval needs a staff permission and is bound to the exact text I reviewed. If someone edits it, the old approval is refused. Approving twice can't create two tickets." Point at the ticket ID. |
| 1:25–1:45 | Ask: *Do you clean swimming pools?* | "Nothing in the documents. It says so, offers a next step, and the run is marked *insufficient evidence*." |
| 1:45–2:00 | Point at the run summary line | "Every run records model calls, retries, tokens, an estimated cost from list prices, and latency split into retrieval and tools. The same runs feed the eval suite: 30 dev cases plus 10 held out." |

**If asked about results:**

- **Live model scores have not been run.** No API key was available. The eval harness
  reports those runs as BLOCKED rather than inventing numbers.
- **What was measured:** retrieval (hit rate @3 of 11/12 → 12/12 with semantic dense
  retrieval) and the harness, using the fixture.
