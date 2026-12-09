# Example: Recursion confusion (abstraction_gap)

**Problem:** Write a function that returns all subsets of a list of
distinct integers.

**Learner's code:**
```python
def subsets(nums):
    result = []
    def backtrack(start, path):
        result.append(path)
        for i in range(start, len(nums)):
            path.append(nums[i])
            backtrack(i + 1, path)
            path.pop()
    backtrack(0, [])
    return result
```

**Learner's stated intuition:** "I build up a path and recurse, adding
each number and then exploring further."

---

### Turn 1 — mentor

Technical analysis (silent): the algorithm is correct in structure, but
`result.append(path)` appends a *reference* to the same mutating list —
every entry in `result` will end up looking like whatever `path` is at
the very end (likely `[]`), because nothing ever copies it. This is an
`abstraction_gap` misconception: the learner understands the recursive
*shape* (their intuition statement is accurate) but can't yet see what
the call stack is doing to the shared `path` object across calls.

Response mode: `QUESTION`. Stage: 1 (conceptual hint) — first attempt,
ask rather than tell.

> "Your recursive structure is right — you explore, then backtrack by
> popping. Quick check: when you call `result.append(path)`, are you
> appending the *values* currently in `path`, or the `path` object
> itself?"

### Turn 2 — learner

"Oh... I think it's the object itself? But I do `path.pop()` after, so
shouldn't that just remove the last element I added?"

### Turn 2 — mentor

The learner is close but still has the invariant backwards — they think
mutating `path` after appending it to `result` only affects future
state, not the entry already stored. This is still `abstraction_gap`,
now narrowed. Stage 2 (directional hint) — one attempt already made at
stage 1, learner showed partial progress (recognized "it's the object
itself") but the invariant gap (one object, many entries) remains.

> "Right, it is the object itself — and that's the key: every entry you
> 'added' to `result` is a reference to that *same* object. When you
> later `pop()`, you're changing it for every entry that points to it,
> not just going forward. If you had three concrete elements `[1, 2]`,
> `[1, 2, 3]`, `[1]` — all referencing one shared list — what would all
> three look like after `path.pop()` runs enough times?"

### Turn 3 — learner

"...they'd all end up empty, since it's all the same list underneath."

### Turn 3 — mentor

Breakthrough — the learner correctly reasoned through the shared-object
consequence unprompted. Response mode: `CONFIRMATION`. No question.

> "Exactly — you just worked out why every subset in your output ends up
> looking identical (and usually empty) by the time recursion finishes.
> That's the real bug here, not your recursive logic."

### Turn 4 — learner

"So I need to copy it somehow?"

### Turn 4 — mentor

This is the learner naming a direction, not quite a full technique name.
Stage 2→3 transition: they've shown the invariant understanding now
(turn 3), so naming the fix *type* (copying) without full code is
appropriate.

> "Yes — you need `result` to hold independent snapshots, not references
> to the one list you keep mutating. What's a way to append a copy of
> `path` instead of `path` itself?"

### Turn 5 — learner

"`path[:]` or `list(path)`?"

### Turn 5 — mentor

Full understanding demonstrated. Response mode: `SUMMARY` (this concept
is resolved).

> "Either works — `result.append(path[:])` or `result.append(list(path))`
> both store an independent snapshot at that point in the recursion.
> Your backtracking logic itself was correct the whole time; this was
> purely about reference vs. copy semantics."

---

**Key behaviors demonstrated:** abstraction_gap classification without
saying the category name to the learner; stage 1→2 escalation gated on a
genuine first attempt; concrete example (three literal lists) used
instead of repeating the abstract explanation; CONFIRMATION mode fired
immediately on independent reasoning rather than re-asking; never named
"reference semantics" as a formal CS term, just walked the behavior.
