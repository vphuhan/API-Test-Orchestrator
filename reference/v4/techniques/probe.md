# Technique: before and after probe

Use when the requirement is about an effect: data saved, deleted, recalculated, or unchanged when a request is rejected.

1. Before the operation: read and keep the state of every object that may be affected (the main object, children,
   lists, counts).
2. Perform the operation.
3. After the operation: read again and compare with before. The change must match the source exactly, no more, no less.
4. For a rejected operation: the after state must equal the before state.
5. Put both reads into one `kit scenario` so it can be rerun.

Common failure: looking only at the operation's response. A 200 with correct data does not prove the data was saved.
