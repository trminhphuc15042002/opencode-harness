# Sources

The references in this folder condense the material collected in https://github.com/NirmalSilwal/system-design-resources (checked 2026-12-04). No text or file from that repository is copied here: the notes are written in our own words from the published books and papers below, so the repo's PDF copies are not needed.

| Reference | Source | Covered in |
|---|---|---|
| Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), ch.1-12 | `Books/` | `data-intensive.md` |
| DeCandia et al., *Dynamo: Amazon's Highly Available Key-value Store* (SOSP 2007) | repo root | `data-intensive.md` § Lessons, `building-blocks.md` § Replicated key-value store |
| Ghemawat, Gobioff, Leung, *The Google File System* (SOSP 2003) | repo root | `data-intensive.md` § Lessons, `building-blocks.md` § Common features |
| ByteByteGo, *System Design Handbook*; handwritten system design notes | `Books/` | `building-blocks.md` |
| README concept list (caching, partitioning, sharding, load balancing, indexes, proxies, queues, replication, SQL vs NoSQL, CAP, consistent hashing) | `README.md` | `building-blocks.md`, `data-intensive.md` |
| Gamma, Helm, Johnson, Vlissides, *Design Patterns*; Freeman, Robson, *Head First Design Patterns*; `Books/README.md` pattern notes | `Books/` | `code-design.md` |
| Doug Lea, *Concurrent Programming in Java: Design Principles and Patterns* | `Books/` | `code-design.md` § Concurrency in one process |
| Martin Fowler, *Refactoring*, ch.3 (code smells; not in the repo, added for review) | — | `code-design.md` § Smells |

Interview walk-throughs in the repo README (URL shortener, Instagram, Twitter, Dropbox, YouTube, parking lot, chat) are covered only as the feature patterns they share (`building-blocks.md` § Common features).
