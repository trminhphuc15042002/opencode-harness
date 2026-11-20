---
name: system-design-review
description: Use when a plan touches data, scale or failure.
version: 1.0.0
author: Forge Harness
license: MIT
metadata:
  tags: [design, planning, review]
  related_skills: [boring-guardrail, sentinel-risk]
---

# System design review

A checklist for planning and reviewing moderate+ work that adds or changes a data layer, an API, a background job or anything exposed to load or partial failure. It does not replace the task brief; it adds the questions a plan must answer. Skip it for pure UI, copy or config changes.

## Who uses it
- `brainstorm` / `brainstorm-low`: answer the 8 questions below inside the plan, one line each; write `n/a: <reason>` instead of leaving a gap.
- `plan-review`: block a plan that leaves a relevant question unanswered or hides a trade-off.
- `sentinel`: use Q5 and Q7 when the surface is auth, money or untrusted input.

## The 8 questions
1. **Requirements:** what must be true (functional) and how well (latency, volume, availability)? Name the numbers, even rough ones (rows per year, requests per second, peak vs average). No numbers = say so as an assumption.
2. **Data model:** entities, keys, relationships, what is immutable. Which queries run most (read-heavy vs write-heavy)? Which index serves each?
3. **API contract:** inputs, outputs, errors, pagination, versioning. Is each write idempotent (safe to retry)? If not, what stops a double submit?
4. **Scale path:** what breaks first at 10x? Order of remedies: query/index fix, cache, read replica, queue/async, partition. Pick the cheapest that fits the numbers from Q1; do not shard or add a queue "for later".
5. **Consistency:** which data must be strongly consistent (money, ledgers, stock) and which may be stale (dashboards, counters)? State the choice under a network partition (CAP) and the latency cost otherwise (PACELC). Use transactions and constraints before application-level locks.
6. **Failure modes:** what happens on a timeout, a partial write, a duplicate message, a downstream outage, a deploy mid-request? Retries need backoff and a cap; async work needs a dead-letter or a visible failed state.
7. **Security and tenancy:** who may read or write each entity, how is the tenant boundary enforced (query-level, not UI-level), what is logged for audit?
8. **Operability:** how do we know it is broken (metric, log, alert), how do we roll back (migration reversible? flag?), what does it cost to run?

## Quick estimate (before Q4)
One line of back-of-envelope numbers so Q4 picks a remedy that fits: rows or events per day and per year, peak requests per second (average × 3-10 for peaks), payload size × volume = storage per year, and the read:write ratio. Round freely; the point is the order of magnitude (10³ vs 10⁶ rows decides index vs partition).

## Presenting a design (when the plan is a new module or service)
Requirements and non-goals → estimate → API → data model → high-level flow (one diagram) → deep dive on the riskiest part → bottlenecks and what you would change at 10x. Stop at the depth the ticket needs.

## Trade-off rule
Every choice names what it gives up (cache = staleness + invalidation cost; queue = eventual consistency + ops load; denormalizing = write complexity; sharding = no cross-shard joins/transactions). A choice with no stated cost is unreviewed.

## Building blocks (one-line reminders)
- **Cache:** cache-aside by default; define TTL and the invalidation event; never cache what you cannot afford to serve stale.
- **Index:** one per hot query; each index slows writes; composite order = equality columns first, then range.
- **Replication:** copies for availability and read scale; lag means read-your-writes needs routing to primary.
- **Partitioning/sharding:** by a key that spreads load and matches query filters (tenant, time); resharding is costly, so defer until Q1 numbers demand it. Consistent hashing limits data movement when nodes change.
- **Queue:** decouple and absorb bursts; at-least-once delivery means consumers must be idempotent.
- **Load balancer / proxy:** health checks, stateless services behind it, sticky sessions only if unavoidable.
- **SQL vs NoSQL:** default SQL for relational, transactional data; choose NoSQL for a named access pattern SQL cannot serve.

## Project examples (nexora-accounting)
- Money is stored as integer dong; never floats. Q5: ledger writes are strongly consistent inside one DB transaction.
- Posting a journal entry must be idempotent (Q3) and balanced by a constraint, not only by app code.
- Company and fiscal-year scoping is the tenant boundary (Q7); every query filters by it.
- Reports by fiscal year: first fix is an index on (company, year, date) (Q4); partitioning only if row counts from Q1 demand it.

## Output
In the plan: a `## Design checks` section with the 8 answers (one line each), each decision phrased so it can be checked in code (e.g. "Q3: POST /entries is idempotent via unique (company_id, client_ref)"), and a `## Trade-offs` list. Forge copies `## Design checks` into the brief. In a plan review: list unanswered or unjustified items as blocking findings, each with the question number.

## Checking the code against the design (reviewer)
For each line of the brief's `## Design checks`, find the code that implements it and cite `path:line`: the index in the migration, the unique constraint or idempotency key and a test that retries, the tenant filter inside the query (not only the UI), the transaction around the money write, the retry cap or failed state. A decision with no code behind it, or code that contradicts it, is a failed item.
