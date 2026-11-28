### Card: build on the live API, not on made-up data

The brief names `API evidence: <path>`: raw requests and responses captured from the running API. Build on it.

1. Read the whole evidence file first. Use only the fields, types, nullability, status codes and error shapes that appear in its responses. A field you "expect" but cannot see there does not exist.
2. In development the code calls the real API: the dev server, or the evidence's `Base URL:`. Run the app against it and look at the real responses. The back-end work started that server for the capture and stopped it, so if it is not reachable, return a `contract:` blocker asking Forge to start it; never fall back to fake data.
3. No hard-coded sample arrays or objects, no `msw`, `faker`, `mockData`, `MOCK_*`, `__mocks__` or mock service in non-test code. `tools/verify.py` lists any of these under `## Mock data` in `.forge/checks.md` and fails the check.
4. Unit tests may use fixtures, copied verbatim from a `response` block of the evidence file; name the case in the test (`AC2 case 1`). Do not invent a fixture or add a field to one.
5. The API cannot give something the screen needs (a field, a filter, an error code): STOP and return a `contract:` blocker that names the AC, the missing field and the evidence case that lacks it. Do not invent it, derive it from a guess, or work around it with fake data.
6. Never edit the evidence file. A response that no longer matches the API is a `contract:` blocker too.

Report: per screen state or call the evidence case it was built from (`AC<n> case <m>`), the command that ran the app against the real API, and any field you needed that the evidence lacks.
