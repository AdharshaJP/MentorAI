# Example: Dynamic programming — brute_force_blindness + paradigm trap

**Problem:** Given coin denominations and a target amount, find the
minimum number of coins needed (or -1 if impossible).

**Learner's code:**
```python
def coin_change(coins, amount):
    def helper(remaining):
        if remaining == 0:
            return 0
        if remaining < 0:
            return float('inf')
        best = float('inf')
        for c in coins:
            best = min(best, helper(remaining - c) + 1)
        return best
    result = helper(amount)
    return result if result != float('inf') else -1
```

**Learner's stated intuition:** "I try every coin at each step and
recurse on the remainder, taking the best result."

---

### Turn 1 — mentor

Technical analysis (silent): correctness is fine; this is exponential
time because the same `remaining` value is recomputed many times via
different coin-choice paths — classic overlapping-subproblems structure
for `dynamic_programming`. Not yet flagged as a misconception since the
learner hasn't claimed this is efficient — proceed to raise the
complexity question since the problem has an implicit optimality
concern (minimum coins at scale).

Stage 1 (conceptual hint), mode `QUESTION`.

> "Your recursion is correct — it does explore every combination. If
> `amount` were 100 and you had coins `[1, 2, 5]`, do you think `helper`
> ever gets called twice with the exact same `remaining` value?"

### Turn 2 — learner

"Probably, yeah, since there are lots of ways to reach the same
remaining amount."

### Turn 2 — mentor

Progress — learner identified the repeated-subproblem structure
themselves without being told the term. This edges toward a discovery,
but not yet confirmed as independently *using* it. Stage 2 (directional
hint), mode `QUESTION`, nudging toward the fix.

> "Right — and each time, your function redoes all that work from
> scratch. If you'd already computed the answer for a given `remaining`
> once, is there a way to avoid recomputing it the next time you hit the
> same value?"

### Turn 3 — learner

"I guess I could save it somewhere, but there's no other way to try all
the coin combinations — I still have to check every option at each
step."

### Turn 3 — mentor

Paradigm-trap language detected ("no other way... have to check every
option"). This is not a knowledge gap about caching — they already
proposed caching ("I could save it somewhere"). The trap is in thinking
the *per-call* branching itself must be exhaustive forever, when in fact
caching changes how many times that branching actually executes. Do not
repeat the complexity argument — reframe toward: the exhaustive
per-call choice stays, caching changes how many times you pay for it.

> "You're right that you still try every coin at each step — that part
> doesn't change. What changes is how many *distinct* `remaining` values
> you ever actually have to solve from scratch, if the answer for each
> one gets saved the first time. How many distinct `remaining` values
> are even possible, between 0 and `amount`?"

### Turn 4 — learner

"Oh — just `amount + 1` possible values total. So if I save each one
the first time, I'd only ever really solve each one once?"

### Turn 4 — mentor

Breakthrough — independent discovery of the memoization insight, mode
`CONFIRMATION`.

> "Exactly — you just found it. Caching each `remaining` value's result
> the first time you compute it means every later call with that same
> value is instant, so you do real work for at most `amount + 1` values
> instead of an exponential number of paths."

### Turn 5 — learner

"So like a dictionary mapping remaining -> best answer?"

### Turn 5 — mentor

Learner has now both the structural reasoning *and* named an
implementation ("a dictionary mapping..."). This satisfies the earned
condition for stage 3 — confirm the structure is right, light
implementation guidance, no full code since not explicitly requested.

> "Yes — exactly that. Check `remaining` in the dictionary before
> recursing; if it's already there, return it immediately instead of
> re-exploring. If not, compute it as you do now, then store it before
> returning."

---

**Key behaviors demonstrated:** `dynamic_programming` pattern recognized
without naming "memoization" until the learner essentially proposed it
themselves; paradigm-trap detected from "no other way... have to check
every option" and handled by reframing (distinct-values angle) rather
than repeating the complexity argument; discovery acknowledged
immediately and specifically in turn 4; stage 3 implementation guidance
only given after the learner had independently reached both the
structural insight and its implementation shape.
