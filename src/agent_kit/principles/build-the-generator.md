# Build the generator

Applies when the same kind of request repeats over many values, accounts, or objects.

- List the dimensions (account, operation, value, prerequisite object), multiply them into a case table, generate the
  test JSON with a Python script, then `kit test add-json`. Keep the script and the case table in `/work/out`.
- Count how many cases actually reach business logic (not rejected with 400 for bad data). If few get through, fix the
  prerequisite data before concluding "no bug".
- The script is what a reviewer reruns, so keep it instead of typing requests by hand.
