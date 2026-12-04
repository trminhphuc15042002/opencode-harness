# Worked examples: business application (nexora-accounting)

How the 8 questions read for an accounting app. Use them as a model for the phrasing, not as rules for other repos.

- Money is stored as integer dong; never floats. Q5: ledger writes are strongly consistent inside one DB transaction.
- Posting a journal entry must be idempotent (Q3) and balanced by a constraint, not only by app code.
- Two accountants editing the same voucher (Q5): a `version` column checked on save; a stale save is refused with a message, never silently overwritten (`data-intensive.md` § Transactions and isolation, lost update).
- Voucher and invoice numbers are gapless per series (Q2/Q5): a counter row locked in the posting transaction, not a database sequence (`building-blocks.md` § IDs and sequences).
- Company and fiscal-year scoping is the tenant boundary (Q7); every query filters by it, and every cache key carries the company id.
- Reports by fiscal year: first fix is an index on (company, year, date) (Q4); partitioning only if row counts from Q1 demand it. Heavy reports run as a background job (`building-blocks.md` § Common features).
- Adding a required column to vouchers already in production (Q8): add it nullable, backfill in batches, then add the constraint in a later release (`data-intensive.md` § Schema evolution).
