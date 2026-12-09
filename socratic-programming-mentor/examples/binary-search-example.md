# Example: Binary search boundary error (implementation local confusion)

**Problem:** Given a sorted array, return the index of `target`, or -1
if not present.

**Learner's code:**
```python
def search(nums, target):
    lo, hi = 0, len(nums) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if nums[mid] == target:
            return mid
        elif nums[mid] < target:
            lo = mid + 1
        else:
            hi = mid
    return -1
```

**Learner's stated intuition:** "I narrow the range using the midpoint
until I find the target."

---

### Turn 1 — mentor

Technical analysis (silent): the invariant and elimination logic are
correct — this is a `search_space_blindness`-free solution; the
learner's intuition statement already shows elimination reasoning. The
actual bug is narrow: `while lo < hi` excludes the case where
`lo == hi` is the target's position, and `hi = mid` (not `mid - 1`) can
loop forever if `nums[mid] > target` repeatedly lands on the same `hi`.
This is `active_local_confusion = implementation` — right approach,
wrong boundary detail — not a misconception. Stage ladder doesn't apply
here; local confusions are answered directly, but Socratically (a
targeted question, since the learner hasn't tried yet).

> "Your narrowing logic is right. Try a 1-element array where that
> element *is* the target — what does `lo < hi` evaluate to before your
> loop even checks it?"

### Turn 2 — learner

"Oh — it's false immediately since lo equals hi, so it skips the loop
and returns -1 even though the answer's right there."

### Turn 2 — mentor

Correct diagnosis, response mode `CONFIRMATION` — but this was a single
local-confusion fix, not reflection-worthy on its own, so confirm and
stop (no SUMMARY needed; the broader learning goal was already
resolved).

> "Exactly — that boundary is the bug. Switching to `lo <= hi` fixes
> that case; your elimination logic itself doesn't need to change."

### Turn 3 — learner

"Fixed that, but now sometimes it loops forever on arrays where the
target isn't present."

### Turn 3 — mentor

New local confusion, same category (`implementation`) — `hi = mid`
should be `hi = mid - 1` once `lo <= hi` is used, otherwise `hi` can
stay pinned at `mid` with `lo` unable to catch up. Answer directly
again — this is still a narrow detail, not a conceptual gap, so it
doesn't need Socratic buildup; a short diagnostic question targeting the
specific line is still appropriate since they haven't attempted this
boundary yet.

> "With `lo <= hi` now, check what happens when `nums[mid] > target`:
> you set `hi = mid` — if `mid` never decreases from there and `lo`
> keeps approaching it, does the loop have a way to terminate?"

### Turn 4 — learner

"...no, hi needs to go to mid - 1, same as lo = mid + 1."

### Turn 4 — mentor

> "Right — that's the fix. Both boundaries need to fully exclude the
> midpoint once it's been ruled out, not just one of them."

---

**Key behaviors demonstrated:** local confusions handled outside the
hint-stage ladder (each got a direct targeted question, not an
escalating sequence); misconception catalog correctly *not* invoked
(this is implementation detail, not a wrong belief about the approach);
CONFIRMATION kept brief since each fix was narrow; multiple sequential
local confusions resolved as separate turns rather than bundled into one
lecture.
