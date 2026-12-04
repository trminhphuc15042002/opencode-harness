---
name: system-design-review
description: Use when a plan touches data, scale or failure.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  tags: [design, planning, review]
  related_skills: [boring-guardrail, sentinel-risk]
---

# System design review

A checklist for planning and reviewing moderate+ work that adds or changes a data layer, an API, a background job or anything exposed to load or partial failure. It does not replace the task brief; it adds the questions a plan must answer, and a knowledge map that points each answer at the right chapter of the system design books. Skip it for pure UI, copy or config changes.

## Who uses it
- `brainstorm` / `brainstorm-low`: answer the 8 questions below inside the plan, one line each; write `n/a: <reason>` instead of leaving a gap. For each answer that picks a mechanism (an isolation level, a cache, a queue, a pattern), read the matching section of the knowledge map first and name it.
- `plan-review`: block a plan that leaves a relevant question unanswered, hides a trade-off, or picks a mechanism the knowledge map flags as wrong for the stated numbers.
- Reviewers check the brief's `## Design checks` lines in code (section at the end); the security reviewer reads the Q5 and Q7 lines there without loading this skill.

## The 8 questions
1. **Requirements:** what must be true (functional) and how well (latency, volume, availability)? Name the numbers, even rough ones (rows per year, requests per second, peak vs average). No numbers = say so as an assumption.
2. **Data model:** entities, keys, relationships, what is immutable. Which queries run most (read-heavy vs write-heavy)? Which index serves each?
3. **API contract:** inputs, outputs, errors, pagination, versioning. Is each write idempotent (safe to retry)? If not, what stops a double submit?
4. **Scale path:** what breaks first at 10x? Order of remedies: query/index fix, cache, read replica, queue/async, partition. Pick the cheapest that fits the numbers from Q1; do not shard or add a queue "for later".
5. **Consistency and concurrency:** which data must be strongly consistent (money, ledgers, stock) and which may be stale (dashboards, counters)? What happens when two people edit the same record at once: last write wins, a version check that rejects the stale save, or a row lock? Which race does the chosen isolation level still allow (lost update, write skew)? Use transactions and constraints before application-level locks.
6. **Failure modes:** what happens on a timeout, a partial write, a duplicate message, a downstream outage, a deploy mid-request? Retries need backoff and a cap; async work needs a dead-letter or a visible failed state.
7. **Security and tenancy:** who may read or write each entity, how is the tenant boundary enforced (query-level, not UI-level), what is logged for audit?
8. **Operability and migration:** how do we know it is broken (metric, log, alert), how do we roll back (migration reversible? flag?), what does it cost to run? A migration over existing rows: does it lock a large table, how is old data backfilled (in batches, resumable), and can old and new code run side by side during the deploy (expand, migrate, contract)?

## Quick estimate (before Q4)
One line of back-of-envelope numbers so Q4 picks a remedy that fits: rows or events per day and per year, peak requests per second (average × 3-10 for peaks), payload size × volume = storage per year, and the read:write ratio. Round freely; the point is the order of magnitude (10³ vs 10⁶ rows decides index vs partition). Reference numbers are in `references/building-blocks.md` § Estimation.

## Knowledge map (read only the section you need)
The references condense the books in the source repo (see `references/sources.md`). Each section ends with the mistakes it prevents. When an answer leans on one, add `see: <file> § <section>` to that line of the plan so the reviewer can check the reasoning.

| The plan is deciding... | Read | Book |
|---|---|---|
| Two users or two requests touch the same row; which isolation level; locks vs version check | `data-intensive.md` § Transactions and isolation | DDIA ch.7 |
| Read replica, read-your-writes after save, replication lag | `data-intensive.md` § Replication | DDIA ch.5 |
| Partition or shard key, hot spots, secondary indexes across partitions | `data-intensive.md` § Partitioning | DDIA ch.6, Dynamo |
| Adding or renaming a column, an API or message format that old clients still use | `data-intensive.md` § Schema evolution | DDIA ch.4 |
| Index choice, write-heavy vs read-heavy storage, full-text or analytics query | `data-intensive.md` § Storage and indexes | DDIA ch.3 |
| Timeouts, retries, clocks, a job that must run only once, leader election | `data-intensive.md` § Distributed faults | DDIA ch.8-9 |
| Sync data to another store (search, cache, report), events, outbox, exactly-once | `data-intensive.md` § Derived data and events | DDIA ch.10-12 |
| Capacity numbers, availability targets | `building-blocks.md` § Estimation | ByteByteGo |
| Cache strategy, TTL, invalidation, stampede | `building-blocks.md` § Cache | ByteByteGo, notes |
| Queue, background job, notification, email or webhook delivery | `building-blocks.md` § Queue and async work | ByteByteGo |
| Rate limiting, throttling an endpoint | `building-blocks.md` § Rate limiter | ByteByteGo |
| Generated IDs, codes, invoice or document numbers | `building-blocks.md` § IDs and sequences | ByteByteGo |
| Feed, timeline, search-as-you-type, file upload and storage | `building-blocks.md` § Common features | ByteByteGo, GFS |
| Load balancer, stateless service, sessions, CDN | `building-blocks.md` § Scaling the web tier | ByteByteGo |
| A key-value store or quorum reads and writes | `building-blocks.md` § Replicated key-value store | Dynamo |
| A new abstraction, a class hierarchy, swapping behaviour at runtime | `code-design.md` § Patterns by symptom | GoF, Head First |
| Shared mutable state, async callbacks, worker threads | `code-design.md` § Concurrency in one process | Lea |
| Reviewing structure: names, duplication, scattered edits | `code-design.md` § Smells | Fowler |

A pattern or mechanism still has to pass `boring-guardrail`: it needs a present acceptance criterion and, for an abstraction, two concrete current uses.

## Trade-off rule
Every choice names what it gives up (cache = staleness + invalidation cost; queue = eventual consistency + ops load; denormalizing = write complexity; sharding = no cross-shard joins/transactions; stronger isolation = more aborts and retries). A choice with no stated cost is unreviewed.

## Building blocks (one-line reminders)
- **Cache:** cache-aside by default; define TTL and the invalidation event; never cache what you cannot afford to serve stale.
- **Index:** one per hot query; each index slows writes; composite order = equality columns first, then range.
- **Replication:** copies for availability and read scale; lag means read-your-writes needs routing to primary.
- **Partitioning/sharding:** by a key that spreads load and matches query filters (tenant, time); resharding is costly, so defer until Q1 numbers demand it. Consistent hashing limits data movement when nodes change.
- **Queue:** decouple and absorb bursts; at-least-once delivery means consumers must be idempotent.
- **Load balancer / proxy:** health checks, stateless services behind it, sticky sessions only if unavoidable.
- **SQL vs NoSQL:** default SQL for relational, transactional data; choose NoSQL for a named access pattern SQL cannot serve.

Worked examples for a business app (money, tenants, fiscal years): `references/examples.md`.

## Output
In the plan: a `## Design checks` section with the 8 answers (one line each), each decision phrased so it can be checked in code (e.g. "Q3: POST /entries is idempotent via unique (company_id, client_ref)"), and a `## Trade-offs` list. Forge copies `## Design checks` into the brief. In a plan review: list unanswered or unjustified items as blocking findings, each with the question number.

## Checking the code against the design (reviewer)
For each line of the brief's `## Design checks`, find the code that implements it and cite `path:line`: the index in the migration, the unique constraint or idempotency key and a test that retries, the version check or lock that stops a concurrent overwrite, the tenant filter inside the query (not only the UI), the transaction around the money write, the batched backfill, the retry cap or failed state. A decision with no code behind it, or code that contradicts it, is a failed item.
