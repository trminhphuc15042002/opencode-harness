# Data-intensive design notes

Condensed from *Designing Data-Intensive Applications* (Kleppmann) and the Dynamo and GFS papers. Written in our own words as decision aids; open the book chapter when a decision is hard to reverse.

## Reliability, scalability, maintainability (DDIA ch.1)
- Describe load with a named parameter (requests/s, rows written/day, fan-out per post, concurrent users) and performance with percentiles (p95, p99), not averages: the slowest requests often belong to the biggest customers.
- One slow backend call in a request that fans out to many makes the whole request slow (tail latency amplification). Fewer serial calls beat faster calls.
- Faults are normal (disk, network, a bad deploy, a human typo); design so a fault does not become a failure: retries with a cap, rollback, a reversible migration, a way to replay.
- Prevents: "fast on average" designs that time out for the largest tenant.

## Storage and indexes (DDIA ch.3)
- B-tree indexes (Postgres, MySQL, SQL Server) update in place: good for reads and range scans, each index adds write cost. LSM-tree stores (RocksDB, Cassandra) append and compact: high write throughput, reads may check several files.
- An index serves a query only if its leading columns match the filter. Equality columns first, then the range or sort column. Check with `EXPLAIN` on realistic row counts, not an empty dev database.
- A covering index (including the selected columns) avoids the table lookup on a hot read.
- Transaction processing (many small reads and writes by key) and analytics (scan millions of rows, aggregate few columns) want different layouts. A heavy report on the primary database competes with user traffic: run it on a replica, a materialized summary table, or a columnar store when Q1 numbers say so.
- Full-text search in SQL with `LIKE '%x%'` cannot use a normal index; use the database's full-text index or a search engine as a derived store.
- Prevents: missing or wrongly ordered composite indexes; reports that slow down writes.

## Schema evolution (DDIA ch.4)
- Old and new code run at the same time during every rolling deploy, and mobile or cached clients live for weeks. New code must read old data (backward compatible) and old code must tolerate new data (forward compatible).
- Safe changes: add an optional field or nullable column with a default; stop writing a field before removing it. Unsafe in one step: rename, change type, make a column required, reuse a field name with a new meaning.
- Expand, migrate, contract: add the new column or field beside the old one, write both, backfill old rows in batches, switch reads, then drop the old one in a later release.
- Enums and status codes: unknown values must not crash the reader; add a default branch.
- Prevents: a deploy that breaks clients still running the previous version; a migration that cannot be rolled back.

## Replication (DDIA ch.5)
- Single leader with followers is the default. Asynchronous followers lag, usually milliseconds, sometimes minutes.
- Anomalies that lag causes, and their fixes:
  - **Read-your-writes:** a user saves, then reloads from a replica and sees the old value. Read the user's own recent writes from the leader (for a time window or by tracking the write position).
  - **Monotonic reads:** two reads hit different replicas and time appears to go backwards. Pin a user's reads to one replica.
  - **Consistent prefix:** an answer appears before its question. Keep causally related writes in one partition or order them.
- Multi-leader and leaderless setups accept writes in several places and must resolve conflicts (last write wins loses data silently). Avoid unless offline or multi-region writes are a stated requirement.
- Prevents: "saved but not shown" bug reports after adding a read replica.

## Partitioning (DDIA ch.6, Dynamo)
- Partition by a key that spreads load and matches the common filter: tenant id, or tenant plus time. Range partitioning keeps range scans cheap but can create hot spots (all of today's writes land on one partition); hash partitioning spreads load but loses range scans.
- A hot key (one huge tenant, one celebrity account) needs its own handling: split the key with a suffix, or give that tenant its own partition.
- A secondary index on a partitioned table is either local (each query asks every partition) or global (writes update a remote index asynchronously). Both have a cost; name it.
- Rebalancing: use many more partitions than nodes, or consistent hashing, so adding a node moves only a fraction of the data. Never `hash(key) mod N`.
- Prevents: sharding before the numbers need it; a partition key that forces every query to scan every partition.

## Transactions and isolation (DDIA ch.7)
The concurrency question (Q5). Name the race, then the cheapest fix that closes it.

| Race | What happens | Fix |
|---|---|---|
| Dirty read / dirty write | see or overwrite uncommitted data | any isolation level above read uncommitted (the default nearly everywhere) |
| Lost update | two read-modify-write cycles; the second save erases the first (two clerks edit one invoice, two requests increment a counter) | atomic update (`SET qty = qty - 1`), `SELECT ... FOR UPDATE`, or a version column checked on save (`WHERE id = ? AND version = ?`, zero rows updated = conflict shown to the user) |
| Read skew | a report reads half before and half after another transaction (totals do not add up) | snapshot isolation / repeatable read for long reads, or read from one consistent snapshot |
| Write skew | two transactions each check a condition, then write different rows, together breaking a rule (two approvers each think the other is still on duty; two bookings for one slot) | serializable isolation, lock the rows the check reads (`FOR UPDATE`), or turn the rule into a unique or exclusion constraint |
| Phantom | the check reads rows that do not exist yet, so there is nothing to lock | a unique constraint, a materialized "slot" row to lock, or serializable |

- Read committed is the common default (Postgres, SQL Server); it does not stop lost updates or write skew. Snapshot isolation stops read skew, not write skew. Serializable stops all of them at the cost of aborts the code must retry.
- A constraint in the database (unique, check, foreign key, exclusion) is the strongest and cheapest guard: it holds for every code path, including scripts and future services.
- Long transactions hold locks and bloat snapshots; never wait for a user or a remote HTTP call inside one.
- Prevents: duplicate bookings, negative stock, overwritten edits, unbalanced ledgers.

## Distributed faults (DDIA ch.8-9)
- A timeout does not tell you whether the remote side did the work. Every retried call must be idempotent: an idempotency key stored with a unique constraint, or a natural key.
- Clocks on different machines disagree by milliseconds to seconds. Do not order events across machines by wall-clock time, and do not trust "last write wins" by timestamp for data that matters. Use a database sequence, a version number, or a logical clock.
- A process can pause (GC, VM migration) after taking a lock and keep acting after the lock expired. A distributed lock needs a fencing token: an increasing number the storage checks, rejecting older tokens.
- "Run this job once" across several instances: let the database decide (a row claimed with `UPDATE ... WHERE claimed_by IS NULL`, `SELECT ... FOR UPDATE SKIP LOCKED`, an advisory lock) rather than an in-memory flag.
- Linearizability (every read sees the latest write) is needed for uniqueness, leader election and balances; it costs latency and availability during a network split (CAP), and latency even without one (PACELC). Everything else can usually be eventually consistent.
- Consensus (one agreed value among nodes) is hard to build; reuse the database, etcd, ZooKeeper or a managed lock service.
- Prevents: double charges on retry, two cron instances sending the same email, a stale lock holder corrupting data.

## Derived data and events (DDIA ch.10-12)
- Keep one system of record; caches, search indexes, report tables and other services' copies are derived and can be rebuilt from it.
- Writing to the database and then to a queue or search index is a dual write: one can fail, or two requests interleave, and the stores disagree for good. Use a transactional outbox (write the event row in the same transaction; a relay publishes it) or change data capture from the database log.
- Consumers get messages at least once and sometimes out of order. Make handlers idempotent (store processed message ids, or upsert by key) and carry a version so an older event does not overwrite a newer state.
- "Exactly once" in practice means at-least-once delivery plus idempotent processing.
- Event sourcing (store every change as an event, derive state) gives a full audit trail and replay, at the cost of schema evolution of events and slower reads; adopt only when audit or replay is a requirement.
- A batch rebuild from the source of truth is the repair path when a derived store drifts; plan how to run it.
- Prevents: search results or caches that never catch up after a failed write; duplicate side effects from redelivered messages.

## Lessons from the papers
- **GFS:** one coordinator for metadata, many storage nodes for data; clients talk to the coordinator only to find where the data is, then move data directly. Large chunks, append-mostly writes, replicas across racks. The general lesson: keep metadata small and central, keep bulk data paths away from the coordinator.
- **Dynamo:** always writable key-value store. Consistent hashing with virtual nodes, N replicas, tunable quorum (R + W > N for read-your-write overlap), sloppy quorum and hinted handoff during failures, version vectors to detect conflicting writes that the application must merge (the shopping cart). The lesson: choosing availability over consistency moves conflict resolution into the application.
