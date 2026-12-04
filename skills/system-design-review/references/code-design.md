# Code design notes

Condensed from *Design Patterns* (Gamma, Helm, Johnson, Vlissides), *Head First Design Patterns*, *Concurrent Programming in Java* (Lea) and the code smells of *Refactoring* (Fowler). Written in our own words. A pattern is a name for a solution to a problem you already have; reach for it only when the symptom is present now (`boring-guardrail`).

## Principles (Books/README.md of the source repo)
- Prefer composition over inheritance: pass in the behaviour that varies instead of subclassing to override it.
- Depend on an interface, not a concrete class, only where something actually varies (two implementations today, or a test double at a slow or external boundary). One implementation behind an interface is a hypothetical seam; inline it.
- Keep what changes together in one module; split a module that changes for unrelated reasons.

## Patterns by symptom
| Symptom in the plan or code | Pattern | Cost |
|---|---|---|
| A `switch` on a type or mode repeated in several places, each new mode edits them all | **Strategy** (a map from mode to function or object), or **State** when the mode changes over the object's life (a document moving draft → approved → posted) | one more indirection; overkill for two cases in one place |
| Many optional constructor parameters, objects built in steps | **Builder**, or a plain options object | extra type to keep in sync |
| Choose which class to create from input or config | **Factory** function | hides the concrete type from readers |
| Wrap a third-party SDK or a legacy API so the rest of the code does not depend on its shape | **Adapter** (one per external boundary) | one more layer to update when the SDK changes |
| A simple entry point to a messy subsystem | **Facade** | can become a god object; keep it thin |
| Add behaviour around calls (logging, caching, retry, auth) without editing the callee | **Decorator** / middleware | ordering bugs between decorators |
| Control access to an expensive or remote object (lazy load, cache, permission check) | **Proxy** | hides latency from the caller |
| Several modules must react to one event without the sender knowing them | **Observer** / domain events (in process) | harder to trace; failure in one listener must not undo the sender unless intended |
| A request passes through a sequence of handlers that may stop it (validation, approval chain) | **Chain of responsibility** / pipeline | order becomes configuration that must be tested |
| An action must be queued, retried, undone or audited | **Command** (an object or record describing the action) | more types; pairs well with a job queue |
| The same algorithm skeleton with a few varying steps | **Template method**, but prefer passing the steps as functions (Strategy) | inheritance coupling |
| Tree of items treated uniformly (menu, chart of accounts, folder) | **Composite** | uniform interface can hide leaf-only operations |
| Undo or snapshot of an object's state | **Memento** | memory per snapshot |
| Global single instance | **Singleton**: avoid; inject one shared instance instead (hidden global state breaks tests and multi-tenant isolation) | — |

Frameworks already supply many of these (dependency injection, middleware, event emitters, ORM unit of work); use the framework's version before writing one.

## Concurrency in one process
- **Safety** (nothing bad happens: no corrupted state) and **liveness** (something good eventually happens: no deadlock, no starvation) pull against each other; state which one a lock protects.
- Cheapest safe options first: immutable values; data confined to one thread, request or actor; then a single owner that serializes access (a queue, an actor); locks last.
- With locks: one lock per invariant, hold it for the shortest time, never call unknown code or do I/O while holding it, acquire several locks in one global order to avoid deadlock.
- Check-then-act and read-modify-write are races even in single-threaded async code: in JavaScript or Python `async`, every `await` between the check and the act lets another request run. Make the database do the check (constraint, conditional update) or hold a per-key lock across the await.
- In-process locks do not protect anything across instances; use the database (see `data-intensive.md` § Transactions and isolation).
- Wait for a condition with a guarded wait (a condition variable, a promise, a semaphore), never a sleep loop. Bound every wait with a timeout.
- Shared caches and memoization in a long-running server are shared mutable state: key them by tenant and make them safe for concurrent fills.

## Smells
Judgement calls, never blocking on their own; a documented repo standard overrides them. Each names the usual fix.
- **Mysterious name:** a name that does not say what it does or holds → rename; if no honest name comes, the design is unclear.
- **Duplicated code:** the same logic in two hunks or files → extract once, call it from both.
- **Feature envy:** a function that mostly reads another object's data → move it next to that data.
- **Data clumps:** the same few fields or parameters travel together → give them one type.
- **Primitive obsession:** a string or number standing in for a domain concept (money, status, tax code) → a small type with its own rules.
- **Repeated switches:** the same branching on the same type in several places → Strategy or one shared map.
- **Shotgun surgery:** one change needs edits in many files → gather what changes together.
- **Divergent change:** one module edited for unrelated reasons → split it.
- **Speculative generality:** hooks, parameters or abstractions with no current caller → delete until needed.
- **Message chains:** `a.b().c().d()` → one method on the first object that hides the walk.
- **Middle man:** a class that only delegates → call the target directly.
- **Refused bequest:** a subclass that ignores most of what it inherits → composition instead.
