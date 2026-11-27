# Technique: equivalence partitioning (EP)

Use when the requirement is about a set of allowed or forbidden values (enum, type, role, format).

1. List the partitions. Each allowed value is a valid partition (try them all for a small set; one representative per
   meaning group for a large set). Invalid partitions: a value outside the set, wrong type, empty, `null`, wrong case.
2. Valid partitions: `allow`. The request succeeds AND reading back shows the value you sent. A 2xx alone is not enough.
3. Invalid partitions: `deny`. 4xx, not 5xx, and reading back shows nothing changed.
4. Generate with a script (principle `build-the-generator`), one test per partition, named after it:
   `<stage>-R0012-ep-<partition>`.

Common failure: trying one valid value and calling it a pass. Real bugs often sit in the second valid value, which the
server rejects or stores wrongly.
