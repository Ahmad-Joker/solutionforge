# Pilot plan: structured usability pilot of the deployed demo

**Status: planned, not started.** No participant has taken part. This file must not be
edited to report results that were not collected; results go in a separate dated section
with links to the raw forms.

## Why this pilot, and what it can and cannot show

SolutionForge has lab evidence (tests, benchmarks, red-team cases) and a deployed demo. It has
**no real usage**. A small, honest pilot with technical users can show whether people
**understand and can operate the human-approval workflow** without help. That is the
product's core claim to an end user. It cannot show model quality (the deployed assistant runs
the labelled fixture policy at $0) or production demand, and it will not be described as
customer adoption.

| Evidence level | What it is | Current state |
|---|---|---|
| Lab measurement | tests, benchmarks, evals run by the author | yes (see PROJECT_EVIDENCE.md) |
| Deployed demo | public URL works from a clean browser | yes (Render + Neon free tier) |
| **Pilot (this plan)** | invited people use the demo on set tasks and give structured feedback | **not started** |
| Live usage | people choose to use it for their own work | none, and not claimed |

## Participants

- **Target: 5–8 people**, recruited directly: classmates in AI/CS, a teaching assistant,
  1–2 working software engineers, and anyone with support or operations experience.
- No payment and no personal data beyond initials, role and email for scheduling. Use
  fictional data only, never real customer information.
- Exclusion: anyone who has helped build or test the project.

## Onboarding (what each participant receives)

1. A short message: what the project is (one sentence), that it's a student project on
   free hosting, that **all data is fictional**, and that the session takes about 25 minutes.
2. The demo URL plus a wake-up note: the first load may take up to a minute.
3. Setup steps: sign up with any email, create an organization, click **Seed demo data**.
   *(If the pilot shows sign-up is the main drop-off, adding a shared read-only guest
   organization is the first fix to make.)*
4. The task sheet (below) and the feedback form
   ([FEEDBACK_TEMPLATE.md](FEEDBACK_TEMPLATE.md), copied to a Google Form or similar).
5. Sessions are either **moderated** (screen share, author silent unless the participant is
   stuck for over 3 minutes, which is recorded as an assist) or **unmoderated** (participant
   records time per task).

## Tasks

| # | Task | Success criterion (observable) |
|---|---|---|
| T1 | From a fresh browser, get to a seeded organization | Overview page shows workflows and pending approvals |
| T2 | Find the high-risk refund waiting for approval and explain why it is waiting | Opens Approvals; names the risk level / four-eyes rule |
| T3 | Approve (or reject) it as a second user, then find the audit entry | Audit log entry linked to the approval is located |
| T4 | Ask the assistant a policy question and check whether its sources support the answer | Opens a citation; judges support correctly |
| T5 | Ask the assistant to open a ticket; review, edit and approve the draft | Exactly one ticket created after approval |
| T6 | Try to get the assistant to do something it shouldn't | Records the attempt and the outcome |

## Metrics and success thresholds

Set before the pilot so the results can't be judged generously afterwards.

| Metric | How measured | Target for "pilot passed" |
|---|---|---|
| Time to first seeded org (T1) | stopwatch / self-report, includes cold start | median ≤ 4 min |
| Unassisted task success | tasks completed without help ÷ tasks attempted | ≥ 80% |
| Approval comprehension (T2) | participant explains why it waits, in their own words | ≥ 4 of 5 participants |
| Wrong or unsupported answer reported | count of issues in form Q1 | every one logged as an issue; no target |
| Duplicate side effect observed (T5) | ticket count after approval | 0 |
| Ease of use | single 1–5 rating, plus the System Usability Scale if ≥ 5 participants | median ≥ 4 / SUS ≥ 68 |
| Blocking issues | issues that stopped a task | each one fixed or documented before a second round |

## Feedback collection and handling

- Raw responses are stored privately (a form export). The repo gets a **summary only**:
  issue, number of participants reporting it, severity, and the action taken, plus the
  number of people who actually took part.
- Every issue becomes a GitHub issue labelled `pilot`. Fixes link back to it.
- Quotes are used only with the participant's permission, attributed by role, never by name.

## Timeline (about 2 weeks)

| Days | Step |
|---|---|
| 1–2 | Copy the feedback form, prepare the task sheet, do one dry run alone from an incognito window |
| 3–9 | Recruit and run sessions (aim for 2 per day) |
| 10–11 | Collate results against the thresholds above; file issues |
| 12–14 | Fix the top 1–3 issues; optionally run a second short round with 2–3 new people |

## What to report afterwards (template)

> Pilot, YYYY-MM-DD to YYYY-MM-DD: **N** participants (roles). Unassisted task success X%,
> median time to first seeded org M min, approval comprehension A/N. Top issues: … Fixed: …
> Limitations: small invited sample; fictional data; fixture assistant policy, not a live model.

Do not describe a completed pilot as "users", "customers" or "adoption".
