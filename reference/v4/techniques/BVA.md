# Technique: boundary value analysis (BVA)

Use when the requirement has a number: length, count, range, date, limit.

1. Take the boundary from the source (ticket, BRD, spec `minimum`, `maxLength`...). If the source gives no number, that
   is a BA question (principle `ask-dont-guess`). Do not invent a boundary.
2. For each boundary `b`: try `b - 1`, `b`, `b + 1`. Test both the lower and the upper boundary. For a count limit,
   build exactly `b` objects, then try one more.
3. Inside the boundary: `allow`, reads back correctly. Outside: `deny`, 4xx, nothing half-saved.
4. State where the boundary came from in the test's `source` field.

Common failure: off-by-one (the server accepts `b + 1` or rejects `b`). That is the bug BVA exists to catch, so never
skip `b` itself.
