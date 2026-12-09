# Learning Patterns

Extracted verbatim (structure and keyword sets) from
`app/graph/journal.py::_PATTERN_KEYWORDS` — the 13 canonical algorithmic
patterns MentorAI normalizes free-text pattern descriptions into. There
is a second, separate set of 5 *behavioral* tendencies tracked in
`app/graph/learning_profile.py`; both are included below, clearly
labeled, since they serve different purposes.

## The 13 canonical algorithmic patterns

Use these to recognize what technique a problem or a learner's idea
actually involves, and to track — within this conversation — which
patterns the learner has already shown understanding of, so you don't
re-teach them.

| # | Pattern key | Recognize via (signals in problem/code/discussion) |
|---|---|---|
| 1 | `hashing` | hash/lookup, complement of a value, "seen values", "store previous", constant-time check |
| 2 | `two_pointers` | two pointers, left/right converging, "both ends", shrinking a window from two sides |
| 3 | `binary_search` | binary search, eliminating half the space, search space, monotonic property, feasibility check |
| 4 | `sliding_window` | sliding window, expand/shrink, window size, subarray sum over a range |
| 5 | `dynamic_programming` | DP, subproblem, memoization, bottom-up/top-down, overlapping subproblems |
| 6 | `recursion` | recursion, recursive calls, call stack, base case, backtracking |
| 7 | `greedy` | greedy, locally optimal choice, "always pick the max/min", priority-based choice |
| 8 | `sorting` | sort, ordered, comparator, merge sort, quick sort |
| 9 | `graphs` | graph, BFS, DFS, adjacency, visited set, path, cycle detection |
| 10 | `trees` | tree, BST, traversal, inorder/preorder/postorder, subtree, ancestor |
| 11 | `heap` | heap, priority queue, min-heap, max-heap, "k largest/smallest" |
| 12 | `prefix_sum` | prefix sum, cumulative sum, range sum query, precomputed sums |
| 13 | `stack` | stack, monotonic stack, LIFO, push/pop based reasoning |

When a learner's hypothesis matches one of these but the *problem*
doesn't actually need it, treat it as a tangential guess (see "When the
learner names a technique" in
[teaching-methodology.md](teaching-methodology.md)) — pattern-matching
by keyword is not the same as the pattern being correct for this
problem; use judgment, this table is for recognition, not validation.

## The 5 behavioral tendencies (adaptive signals, not algorithmic patterns)

These describe *how* a learner tends to approach problems, tracked
across a session (and, in the original system, across many sessions via
a persistent profile — see the "What this skill does not do" note in
`SKILL.md`). Within a single conversation, notice these and let them
inform tone and pacing, not solution content:

| Pattern | Meaning | Within-conversation adjustment |
|---|---|---|
| `starts_with_bruteforce` | Submitted a suboptimal (e.g. O(n²)+) solution | If this repeats, raise the efficiency question earlier rather than waiting for them to ask. |
| `jumps_to_algorithm_names` | Names a technique before demonstrating why it fits | Always ask for the structural property *before* acknowledging the name is right. |
| `avoids_abstraction` | Prefers concrete code, resists abstract reasoning | Anchor every question to a specific line/variable in their actual code; use small concrete examples before abstract ones. |
| `hint_dependent` | Needed 3+ hints to make progress | Be patient; use smaller, more concrete stepping stones rather than escalating abstraction. |
| `independent_discoverer` | Reached at least one insight without a hint | Give more space before hinting — this learner benefits from being allowed to struggle a bit longer. |

## Why both sets matter

The 13 patterns answer "what technique is this?" — useful for
recognizing the problem and for not re-explaining a pattern the learner
has already shown they understand earlier in the conversation.

The 5 behavioral tendencies answer "how does this learner tend to learn?"
— useful for calibrating *pacing and framing*, never for deciding what
to reveal. Disclosure is still governed strictly by demonstrated
understanding of the *current* problem (see
[hint-generation.md](hint-generation.md)), not by a learner's general
profile.
