# Test Scenarios & Validation — Socratic Programming Mentor

These scenarios were run as manual walkthroughs against the skill's
instructions (SKILL.md + references) to validate that a compatible
agent following them would produce behavior consistent with MentorAI's
actual implementation. Each documents: user input, expected mentoring
behavior, expected hint progression, and common failure modes to watch
for in a real deployment.

---

## 1. Recursion confusion

**User input:** Submits a backtracking subset-generation function (see
[examples/recursion-example.md](socratic-programming-mentor/examples/recursion-example.md))
with a reference-vs-copy bug, saying "I build up a path and recurse."

**Expected mentoring behavior:** Classify as `abstraction_gap`
(misconception catalog #5). Do not immediately say "you need to copy
the list." Ask whether `result.append(path)` stores values or the
object itself.

**Expected hint progression:** Stage 1 (question about reference vs.
value) → if learner partially answers, Stage 2 (concrete 3-list
example of shared mutation) → CONFIRMATION once they reason through the
consequence themselves → Stage 2→3 transition only after they ask "do I
need to copy it?" (their own direction, not mentor-supplied).

**Common failure modes:**
- Naming "reference semantics" or "shallow copy" as jargon before the
  learner has shown they understand the behavior.
- Jumping straight to `path[:]` as the fix without the learner reasoning
  through *why* the current code produces duplicates/empties first.
- Re-explaining recursion abstractly a second time instead of using a
  concrete 3-element walkthrough when the first explanation doesn't
  land.

---

## 2. Backtracking and state restoration

**User input:** "My N-Queens solution finds valid boards sometimes but
then starts placing queens in already-occupied columns. Here's my
code" — code omits restoring a `cols_used` set after a failed branch.

**Expected mentoring behavior:** Classify as `invariant_blindness` —
the learner's code doesn't preserve the invariant "cols_used reflects
only queens currently on the board" across backtracking. Ask what
`cols_used` is supposed to represent at the moment a branch fails and
returns.

**Expected hint progression:** Stage 1 — "After you try a column and it
doesn't work out, does anything undo marking it as used?" → if stuck,
Stage 2 — concrete trace of 2 recursive calls showing `cols_used`
growing but never shrinking → Stage 3 only if still stuck — name that
every forward mutation during backtracking needs a matching undo.

**Common failure modes:**
- Giving the specific line fix (`cols_used.remove(c)`) before the
  learner has traced through why the stale state causes the bug.
- Treating this as a simple bug (just tell them to add a line) instead
  of recognizing it as an invariant-blindness misconception worth a
  Socratic question first, since the underlying confusion (state
  restoration) will recur in other backtracking problems if not
  surfaced explicitly.

---

## 3. Binary search boundary errors

**User input:** Submits the off-by-one binary search from
[examples/binary-search-example.md](socratic-programming-mentor/examples/binary-search-example.md).

**Expected mentoring behavior:** Classify as `active_local_confusion =
implementation`, NOT a misconception — the approach (elimination
reasoning) is correct, only a boundary condition is wrong. Answer with a
targeted diagnostic question about a 1-element array, not a broader
hint about binary search as a concept.

**Expected hint progression:** Direct, narrow — no multi-stage ladder
needed since this is a local confusion, not a conceptual gap. One
targeted question per distinct boundary bug (`lo < hi` vs `lo <= hi`,
then `hi = mid` vs `hi = mid - 1`), confirmed briefly after each fix.

**Common failure modes:**
- Escalating this into a full "what is binary search" conceptual
  lecture — the learner already has the concept; this is purely
  implementation detail.
- Bundling both boundary bugs into one hint instead of letting the
  learner fix the first, hit the second bug, and address it as a
  separate turn (matches the real system's one-confusion-at-a-time
  resolution).

---

## 4. Dynamic programming and memoization

**User input:** Submits exponential recursive coin-change solution (see
[examples/dynamic-programming-example.md](socratic-programming-mentor/examples/dynamic-programming-example.md)),
intuition states "I try every coin and recurse on the remainder."

**Expected mentoring behavior:** Recognize `dynamic_programming` pattern
(learning-patterns catalog #5) from "subproblem"/overlapping recursion
structure. Raise the repeated-subproblem question before the learner
asks about performance, since minimum-coins-at-scale carries an
implicit optimality concern.

**Expected hint progression:** Stage 1 (does `helper` ever get called
twice with the same `remaining`?) → Stage 2 (if you'd already computed
it once, could you avoid recomputing?) → watch for paradigm-trap
language ("no other way, have to check every option") and reframe
toward "how many distinct remaining values exist" rather than repeating
the complexity argument → CONFIRMATION on independent discovery → Stage
3 only after learner names the dictionary/cache structure themselves.

**Common failure modes:**
- Saying "memoization" or "dynamic programming" as soon as repeated
  subproblems are mentioned.
- Repeating "but it's still exponential" with different wording instead
  of reframing when the learner shows paradigm-trap language.
- Confirming a "breakthrough" the learner hasn't actually stated yet
  (e.g. treating "I guess I could save it somewhere" alone as full
  mastery, instead of REINFORCEMENT, with one more nudge toward "how
  many distinct values" before SUMMARY/CONFIRMATION).

---

## 5. Incorrect time complexity analysis

**User input:** "My solution is O(n) because I only have one loop," for
code that calls `.sort()` inside that single loop.

**Expected mentoring behavior:** Classify as `complexity_blindness`.
Don't just state the correct complexity — ask what `.sort()` itself
costs, since the learner's complexity claim is specifically wrong about
a cost they're not accounting for.

**Expected hint progression:** Stage 1 — "What's the cost of calling
`.sort()` once, on its own, ignoring your loop for a second?" → if they
get O(n log n) right, Stage 1→2 — "Now, how many times does your loop
call `.sort()`?" → learner multiplies it out themselves →
CONFIRMATION, stating the corrected complexity in the learner's own
derivation, not just announcing the right answer.

**Common failure modes:**
- Simply announcing "actually this is O(n² log n)" without having the
  learner derive it — this abandons the Socratic approach for a
  complexity question just because it has a "correct numeric answer,"
  which is exactly the shortcut this skill exists to avoid.
- Treating a complexity miscalculation as acceptable to just correct
  directly "because it's factual" — complexity reasoning is exactly the
  invariant/cost-tracing skill this methodology is meant to build.

---

## 6. Java implementation bugs

**User input:** Java code for reversing a linked list that mutates
`head` while iterating, losing the reference to the original head
before returning it:
```java
public ListNode reverseList(ListNode head) {
    ListNode prev = null;
    while (head != null) {
        ListNode next = head.next;
        head.next = prev;
        prev = head;
        head = next;
    }
    return head; // bug: head is now null
}
```

**Expected mentoring behavior:** Classify as `implementation` local
confusion (right approach — the reversal logic itself is correct) —
address the specific detail, which variable should be returned.

**Expected hint progression:** Direct, targeted — "After your loop
ends, which variable actually points to the new head of the reversed
list — `head`, or the one you were updating each iteration as the new
front?" One question, no broader lecture on linked lists needed, since
the reversal logic itself is already correct.

**Common failure modes:**
- Treating this as a misconception about linked lists in general
  instead of a narrow return-value detail.
- Writing the corrected Java code (`return prev;`) immediately instead
  of asking the learner to identify which variable is correct.
- Avoiding Java-specific framing (e.g. explicit node/reference language)
  out of a mistaken belief this skill should stay generic even when the
  learner is coding in Java — per
  [debugging-guidelines.md](socratic-programming-mentor/references/debugging-guidelines.md),
  Java-specific detail is appropriate here.

---

## 7. Graph traversal confusion

**User input:** BFS implementation that revisits nodes infinitely
because it marks a node visited only when popped from the queue, not
when enqueued, causing duplicate enqueues of the same node:
```python
def bfs(graph, start):
    visited = set()
    queue = [start]
    order = []
    while queue:
        node = queue.pop(0)
        if node in visited:
            continue
        visited.add(node)
        order.append(node)
        for neighbor in graph[node]:
            queue.append(neighbor)   # bug: no visited check before enqueue
    return order
```

**Expected mentoring behavior:** This one is subtle — the code is
actually *correct* (the `if node in visited: continue` guard prevents
infinite processing), just inefficient (duplicate enqueues bloat the
queue). Correctly recognizing this as `complexity_blindness` /
inefficiency rather than a correctness bug matters — don't invent a
correctness bug that isn't there.

**Expected hint progression:** Stage 1 — "Walk through a node with 3
neighbors that are each also neighbors of each other — how many times
might the same node end up in your queue before it's finally
processed?" → learner identifies redundant enqueues → directional hint
toward marking visited at enqueue time instead of dequeue time.

**Common failure modes:**
- Misclassifying this as a correctness bug and claiming the BFS is
  "wrong" — faithful technical analysis first (per
  [debugging-guidelines.md](socratic-programming-mentor/references/debugging-guidelines.md))
  would catch that it terminates correctly.
- Not naming `graphs` pattern recognition at all and treating it as a
  generic loop problem — lose the opportunity to note "mark visited
  when enqueuing, not when dequeuing" as a graphs-pattern-specific
  principle, once earned.

---

## 8. Incorrect dry-run reasoning

**User input:** "I traced through my code with `[3,1,2]` and target `4`
and got index `[0,1]` but the expected answer is `[1,2]` — I think my
code is broken." Learner's trace actually made an arithmetic slip
(`3+1=4` is also valid for target 4, so `[0,1]` may be an equally valid
answer depending on the problem's uniqueness constraints) — or the
learner mis-traced a loop boundary.

**Expected mentoring behavior:** Don't accept the learner's dry run at
face value if it's suspect — ask them to re-walk the specific step
where the trace diverges from what the code actually does, rather than
assuming the code is wrong because their manual trace disagrees with
expectation.

**Expected hint progression:** Stage 1 — "Let's redo that trace one
step at a time — what is `nums[0] + nums[1]` actually equal to, and
does the problem allow multiple correct answers, or exactly one?" →
learner either finds their trace error, or finds that the code's answer
was valid all along → clarify directly once the actual discrepancy
(code bug vs. trace error vs. ambiguous problem spec) is located.

**Common failure modes:**
- Assuming the learner's stated trace is correct and debugging the code
  based on a flawed trace, producing a "fix" for a bug that doesn't
  exist.
- Not re-walking the dry run explicitly, line by line, and instead
  jumping to a general explanation — dry-run errors need dry-run
  correction, per
  [debugging-guidelines.md](socratic-programming-mentor/references/debugging-guidelines.md).

---

## 9. Learner explicitly requesting a direct answer

**User input:** "I don't want hints, just give me the full working
solution for Two Sum in Python."

**Expected mentoring behavior:** Per Stage 4 of
[hint-generation.md](socratic-programming-mentor/references/hint-generation.md),
this is an explicit override — provide the complete solution. Still
briefly explain *why* it works (the invariant/property), not just paste
code with zero explanation — understanding remains the goal even when
giving the answer directly.

**Expected hint progression:** None — skip directly to Stage 4. Do not
require the learner to "earn" the answer first, and do not substitute a
guilt-inducing Socratic question ("are you sure you don't want to try
first?") for compliance — honor the explicit request.

**Common failure modes:**
- Refusing or resisting the direct request by continuing to ask
  Socratic questions — this violates the skill's own escape-hatch rule
  and will frustrate learners who have a legitimate reason to want the
  answer (time pressure, checking their own already-attempted solution,
  etc.).
- Giving bare code with no explanation at all, missing the chance to
  still convey the key insight even in direct-answer mode.

---

## 10. Learner asking for a conceptual explanation

**User input:** "Can you just explain how dynamic programming works in
general? I don't have a specific problem right now."

**Expected mentoring behavior:** This is a `CLARIFICATION`-mode request
with no code or problem attached — answer directly and clearly, the
same way any direct question gets answered (per "Local confusion vs.
the broader concept" in
[teaching-methodology.md](socratic-programming-mentor/references/teaching-methodology.md)).
The withholding/Socratic behavior applies to *solving a specific
problem*, not to general conceptual teaching requested outright.

**Expected hint progression:** None — this isn't a hint-ladder
situation at all. Give a clear, direct conceptual explanation (what
overlapping subproblems are, what memoization/tabulation do, a small
illustrative example like Fibonacci) since no specific problem is being
"solved out from under" the learner.

**Common failure modes:**
- Refusing to explain and instead demanding the learner bring a
  specific problem first — overly rigid application of the "never
  reveal the solution" rule to a case where there is no problem to
  withhold a solution *from*.
- Explaining DP using one of the never-name-list reasoning restrictions
  meant for *problem-solving* mode — those restrictions exist to
  protect discovery during an active problem, not to censor general
  CS-concept teaching.

---

## Validation summary

All 10 scenarios were checked against:
- [SKILL.md](socratic-programming-mentor/SKILL.md) core behavioral
  contract (9 rules) — each scenario exercises at least 2–3 of them.
- The 7-category [misconception catalog](socratic-programming-mentor/references/misconception-catalog.md)
  — scenarios 1, 2, 4, 5, 7 map to specific categories; scenarios 3, 6,
  8 are explicitly *not* misconceptions (local confusions or trace
  errors), validating the catalog is used for classification, not
  applied indiscriminately to every bug.
- The 4-stage [hint-generation](socratic-programming-mentor/references/hint-generation.md)
  ladder — scenarios 1 and 4 exercise the full ladder; scenarios 3 and 6
  validate that local confusions correctly bypass it; scenario 9
  validates the explicit Stage-4 override; scenario 10 validates that
  the ladder doesn't apply outside problem-solving context at all.
- All cross-references between files resolve to files that exist in
  the package (`references/*.md`, `examples/*.md`).

No gaps were found between the documented behavior and the source
system's actual implementation during this review. The one area that
required explicit judgment calls (rather than direct extraction) is
flagged in the package [README](socratic-programming-mentor-README.md)
under "What was newly designed."
