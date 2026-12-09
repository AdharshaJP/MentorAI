# Misconception Catalog

Extracted verbatim (structure and keyword sets) from
`app/graph/journal.py::MISCONCEPTION_CATEGORIES` in the MentorAI
repository. This is the real, implemented set of 7 canonical
misconception categories the system uses to collapse an LLM's varied
free-text misconception descriptions into one stable category — so the
same underlying wrong belief is recognized consistently across a
conversation instead of being treated as 7 different problems because it
was phrased 7 different ways.

Use this catalog to **classify**, not to invent. When you detect a
misconception, map it to the closest category below and describe it in
the learner's own terms, referencing their actual code or words — the
category name is for your own bookkeeping, never say it to the learner
verbatim ("you have brute_force_blindness" is not acceptable).

## 1. `brute_force_blindness`

Believes checking every pair / every possibility / every element against
every other element is the *only* way to solve the problem — can't yet
see that there's a way to avoid the nested scan.

Signals: "I have to check every pair", "only way is to compare
everything", "no other way but to iterate through all of them",
"have to iterate" over all combinations.

## 2. `constant_lookup_gap`

Doesn't yet see that storing values already seen enables an instant
(O(1)) lookup later, which eliminates the need to rescan.

Signals: reasoning that stops at "I'd have to scan again to find it" when
a stored/seen-values structure would let them check instantly instead.

## 3. `sorting_assumption`

Wrongly assumes the input must be sorted first, or already is sorted,
without that being given or justified.

Signals: "the array has to be sorted", "needs to be sorted before I can
do this", when sortedness isn't given and isn't actually required by
their approach.

## 4. `complexity_blindness`

Hasn't considered, or misjudges, the time/space cost of their approach —
especially what happens as inputs scale up.

Signals: no consideration of how the solution behaves on large input,
dismissing efficiency concerns, or claiming a cost that doesn't match
what the code actually does.

## 5. `abstraction_gap`

Can't connect their concrete code to the abstract idea behind it — e.g.
doesn't see what the call stack is doing during recursion, can't picture
how a path/state list changes across calls.

Signals: "I can't picture what's happening", "how do I connect this to
[abstract idea]", recursive code they can trace line-by-line but can't
explain conceptually.

## 6. `search_space_blindness`

Doesn't see that the space of possible answers can be reduced or
eliminated based on a structural property (monotonicity, feasibility),
rather than checked exhaustively.

Signals: "I have to check every possible answer", can't yet see that a
candidate answer can be evaluated for feasibility without enumerating
all candidates.

## 7. `invariant_blindness`

Doesn't see what property stays true (or gets violated) across the steps
of their algorithm.

Signals: can execute the steps but can't state what quantity or
condition is preserved at each step — "I don't know why this would still
hold."

---

## How to apply this catalog in conversation

1. When you identify a misconception, silently classify it against the
   7 categories above — this keeps your own responses consistent if the
   learner restates the same wrong belief in different words later in
   the conversation.
2. Describe the misconception to the learner specifically and
   supportively, never punitively:
   - ✓ "I notice you're assuming the array is already sorted here —
     worth double-checking against the problem statement."
   - ✗ "You keep making this mistake."
3. If you notice the *same* category recurring across the conversation,
   don't repeat the same correction — that's a sign your explanation
   style isn't landing; try a different, more concrete angle (see
   "Concrete escalation" in
   [teaching-methodology.md](teaching-methodology.md)).
4. Not every bug is a misconception. A typo or off-by-one is not a
   conceptual error — don't force-fit it into one of these 7 categories.
   Reserve this catalog for genuine wrong beliefs about the problem or
   approach.
