### Card: a form that posts data

What is sent must equal what the person sees. Each line is a fault that passed green tests and a visual check. Test each one that applies.

- An edit made while a post or its confirmation is pending is neither lost nor posted unseen: lock the fields or rebuild the payload (NACC-83)
- A preview that is late, stale or failed never lets a value post that was not shown (NACC-83)
- An invalid value (`31/02`, letters in a number) is an error, never read as "empty, use the default" (NACC-83)
- Combobox: type over a chosen item, clear it, leave half-typed text, add a trailing space, change the field it depends on: text and state agree or the field shows an error (NACC-37, NACC-83)
- A shortcut (Ctrl+S) does not skip the blur that commits the focused field (NACC-37)
- Every "not complete" branch marks its own field: `aria-invalid`, `aria-describedby`, error border, and a test per branch (NACC-50, NACC-83)
- Reset after success clears text, state, errors and a pending confirmation, with no new error on the empty form (NACC-83)
- After a network or server error the person can fix and send again; nothing posts twice (NACC-83)
- Esc in a dropdown does not close the drawer behind it (NACC-80)
- The reason shown for a blocked action matches the condition that blocks it (NACC-49)
- Tests build their own data and pass alone and in any order (NACC-49)
- The expected column of the matching cases in `docs/test-cases.md` follows the new behaviour (NACC-46)
