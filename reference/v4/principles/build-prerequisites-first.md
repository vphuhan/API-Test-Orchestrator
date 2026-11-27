# Build prerequisites first

Applies when you are about to record `blocked` or `skipped`.

- Try at least two ways to build the prerequisite before recording `blocked`: `kit build` with other values, `kit
  scenario` following an action chain, an existing object from `/work/out/values-pool.md` or `/work/out/built.jsonl`.
- The note names the commands you tried and the responses you got. "Missing prerequisite" without commands is not a
  valid reason.
- Each blocking reason must come from an attempt on that exact requirement. Do not copy another requirement's reason.
- One failing `kit build` does not mean the resource does not exist. Check the spec with `rg` first.
