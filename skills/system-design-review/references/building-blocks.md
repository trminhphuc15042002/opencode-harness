# Building blocks

Condensed from the ByteByteGo system design handbook, the handwritten system design notes and the concept articles listed in the source repo. Written in our own words as decision aids for business applications, not interview answers: pick the smallest block the Q1 numbers need.

## Estimation
- Seconds per day ≈ 86 400, round to 10⁵. 1 million requests/day ≈ 12/s average; peak = average × 3-10.
- Latency orders of magnitude: memory read ~100 ns, SSD random read ~100 µs, same-datacenter round trip ~0.5 ms, disk seek ~10 ms, cross-continent round trip ~150 ms. A loop of N database calls costs N round trips; batch them.
- Availability: 99.9 % ≈ 8.8 h down per year, 99.99 % ≈ 53 min. Two services in series multiply their availability; each dependency lowers it.
- Storage per year = rows/day × row size × 365 (+ indexes, often as big again, + replicas). A single Postgres or SQL Server instance comfortably holds hundreds of millions of rows with the right indexes.
- Prevents: queues, caches or shards bought for load that never arrives.

## Scaling the web tier
- Order of steps from one server to many: separate the database from the app, add indexes, make the app stateless (sessions in the database, Redis or a signed token), put several app instances behind a load balancer, add read replicas, add a cache, move static files to object storage and a CDN, move slow work to a queue.
- Stateless means any instance can serve any request: no in-memory sessions, no local file uploads, no in-process cron that would run once per instance.
- Load balancer health checks must test what the instance needs (database reachable), not only that the process is up.
- Prevents: a second instance that silently doubles scheduled jobs or loses uploaded files.

## Cache
- **Cache-aside** (read: cache, else database then fill; write: database then delete the key) is the default. **Write-through** keeps the cache always filled at the cost of write latency. **Write-behind** risks losing writes; avoid for business data.
- Every cached value needs a TTL and a named invalidation event. Delete on write rather than update, so two concurrent writers cannot leave an old value behind.
- Stampede: many requests miss the same hot key at once and all hit the database. Use a lock or single-flight per key, early refresh, or a jittered TTL.
- Never cache across tenants under a key that lacks the tenant id; never cache permission decisions longer than you can tolerate a revoked user keeping access.
- What to cache first: expensive reads that change rarely (reference data, configuration, rendered reports). Not balances or stock.
- Prevents: stale data with no known expiry; one tenant seeing another's cached data.

## Queue and async work
- Move work off the request when it is slow, can fail independently or can wait (email, PDF, import, webhook, notification).
- Delivery is at least once: consumers are idempotent (dedupe by message id, upsert by key). Ordering is only per key or partition, if at all.
- Every job has a retry policy (exponential backoff with jitter, a cap), a dead-letter or failed state the user or an operator can see, and a way to re-run it.
- Keep the message small: an id and a version, not the whole record; the consumer reads the current state.
- Publishing from a database transaction uses the outbox (see `data-intensive.md` § Derived data and events).
- Notifications and webhooks: store the outgoing message first, then deliver; record each attempt; respect user preferences and rate limits of the provider.
- Prevents: lost emails after a crash, duplicate notifications, silent job failures.

## Rate limiter
- Token bucket (allows short bursts, common default), leaky bucket (smooth output rate), fixed window (simple, bursts at window edges), sliding window log or counter (accurate, more memory).
- Key by the thing you protect: user, API key, tenant or IP, per endpoint group. Store counters where every instance can see them (Redis, the gateway), not in process memory.
- Return 429 with `Retry-After`; clients back off. Decide fail-open or fail-closed when the limiter store is down, and write the choice in Q6.
- Prevents: one tenant or script exhausting the database for everyone; brute-force login attempts.

## IDs and sequences
- Database identity or sequence: simplest, ordered, fine for one database. UUID v4: no coordination, random order hurts index locality. UUID v7 or a Snowflake-style id (time + machine + counter): sortable by time and generated without a round trip.
- Gapless business numbers (invoice, voucher, document numbers required by accounting law) are not ids: they need a counter row per series locked inside the same transaction as the document, and a rule for cancelled documents. Sequences skip numbers on rollback, so they cannot serve.
- Short public codes (links, references): random from a large alphabet with a uniqueness constraint and retry on collision; never expose sequential ids where guessing them leaks data.
- Prevents: gaps in invoice numbering; enumerable URLs.

## Common features
- **Feed / timeline:** fan-out on write (push the item to each follower's list; fast reads, expensive for accounts with many followers) or fan-out on read (merge at read time; cheap writes, slower reads). Mixed: push for normal accounts, pull for very large ones.
- **Search as you type:** debounce on the client, prefix index or search engine, cache the top results per prefix; do not query the main table on every keystroke.
- **Files:** upload straight to object storage with a pre-signed URL; store metadata and the owner in the database; scan and size-limit; serve through a CDN or signed download links. Large files upload in chunks so a failed part can resume (the GFS lesson: keep bulk bytes off the metadata path).
- **Chat / live updates:** WebSocket or server-sent events through a gateway that tracks connections; persist messages first, then push; clients fetch missed messages by last-seen id on reconnect.
- **Reports and exports:** run as a background job on a replica or a summary table; notify when ready.
- Prevents: features that work for ten users and fall over at a thousand.

## Replicated key-value store
- Partition with consistent hashing and virtual nodes; replicate each key to N nodes; read from R and write to W nodes. R + W > N gives overlapping quorums (a read sees the latest acknowledged write); smaller R or W trades consistency for latency and availability.
- Detect conflicting versions with version vectors; resolve them in the application or with a merge rule, not by timestamp.
- Repair: hinted handoff for short outages, read repair on access, background anti-entropy (Merkle trees) for drift.
- Most business applications should use a managed store with these properties rather than build one; this section exists to read the vendor's consistency settings correctly.

## Proxies, CDN and DNS
- Reverse proxy or gateway: TLS termination, routing, compression, auth checks, rate limits in one place.
- CDN: static assets and public files near users; set cache headers and version file names so a deploy does not serve stale assets.
- Prevents: per-service copies of TLS and auth logic.
