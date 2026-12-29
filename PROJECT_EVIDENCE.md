# Project evidence

Where to check each claim in the README. The **Type** column separates lab measurements,
CI, the deployed demo and planned work. The project has **no production users**. The
[pilot plan](docs/PILOT_PLAN.md) has not started.

| Claim | Evidence | Type |
|---|---|---|
| Test suite runs on PostgreSQL 16 + pgvector | [CI workflow](.github/workflows/ci.yml), [CI runs](https://github.com/Ahmad-Joker/solutionforge/actions/workflows/ci.yml); local re-run 2026-12-27 on `pgvector/pgvector:pg16`: **746 passed** in 11 min 36 s | CI + local |
| PostgreSQL-only search bug found by benchmark, fixed, guarded | fix in commit [`5de5af5`](https://github.com/Ahmad-Joker/solutionforge/commit/5de5af5); before/after re-run 2026-12-27 in [docs/RETRIEVAL.md](docs/RETRIEVAL.md#beforeafter-re-run-independently-2026-12-27) (keyword recall@5 0.583 → 1.000; test fails when the fix is reverted) | lab measurement, reproduced |
| Hybrid retrieval quality (recall@1 0.938, MRR 0.972 on PostgreSQL) | `tests/integration/test_knowledge.py::test_retrieval_benchmark`; 24 labelled queries over 12 synthetic articles | lab measurement (small synthetic corpus) |
| Prompt-injection resistance with a model scripted to obey the attacker | [docs/SECURITY_TESTING.md](docs/SECURITY_TESTING.md), `apps/api/tests/security/` | automated tests |
| Human approval, four-eyes rule, exactly-once tool execution after approval | [ARCHITECTURE.md §8](ARCHITECTURE.md), approval and executor tests in `apps/api/tests/` | automated tests (simulated connectors) |
| Role-based permissions and tenant isolation (foreign resources return 404) | RBAC/tenancy tests in `apps/api/tests/`; [ARCHITECTURE.md](ARCHITECTURE.md) | automated tests |
| Append-only audit log | PostgreSQL trigger in `apps/api/migrations/`, audit tests | automated tests on PostgreSQL |
| Load behaviour (SLO held at ~68–100 req/s; graceful 503s) | [docs/PERFORMANCE.md](docs/PERFORMANCE.md), `load/` | lab measurement (laptop) |
| Agent eval harness reproduces | dev set with `fixture:policy-v1` re-run 2026-12-27: **16/30**, identical to the recorded baseline in [docs/ASSISTANT_BENCHMARKS.md](docs/ASSISTANT_BENCHMARKS.md) | harness check, **not model quality** |
| Live-model evals and held-out results | **Not run.** They need paid API calls; see [PR #3](https://github.com/Ahmad-Joker/solutionforge/pull/3) and [evals/assistant/HOLDOUT_LOG.md](evals/assistant/HOLDOUT_LOG.md) | not run |
| Deployed demo | [solutionforge-web-ap6j.onrender.com](https://solutionforge-web-ap6j.onrender.com): sign-in page served from a clean browser 2026-12-27 after a ~25 s cold start | deployed demo |

**Pull requests:** [#1](https://github.com/Ahmad-Joker/solutionforge/pull/1) assistant with tool calling and agent evals ·
[#2](https://github.com/Ahmad-Joker/solutionforge/pull/2) post-deploy verification · [#3](https://github.com/Ahmad-Joker/solutionforge/pull/3) adversarial retrieval probe, /usr/bin/bash budget ·
[#4](https://github.com/Ahmad-Joker/solutionforge/pull/4) reproduction of the PostgreSQL benchmark, evidence and pilot plan.

**Real-world validation:** none yet. [docs/PILOT_PLAN.md](docs/PILOT_PLAN.md) defines a small
usability pilot with thresholds set in advance.
