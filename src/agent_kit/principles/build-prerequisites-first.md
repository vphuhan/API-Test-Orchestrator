# Build prerequisites first

Applies when you are about to record a hypothesis as `inconclusive` because a prerequisite is missing.

- Try at least two ways to build the prerequisite before recording `inconclusive`: `kit build` with other values, `kit
  scenario` following an action chain, an object that already exists in the service (list endpoints first).
- The note names the commands you tried and the responses you got. "Missing prerequisite" without commands is not a
  valid reason.
- Each blocking reason must come from an attempt on that exact hypothesis. Do not copy another hypothesis's reason.
- One failing `kit build` does not mean the resource does not exist. Check the repository routes and the service first.
