# Progressive Hint Generation

MentorAI implements hint progression with two mechanisms that work
together:

1. **Reveal levels (0–5)**, from `app/graph/pedagogy.py` — controls how
   much the mentor is *allowed* to disclose at the current point in the
   conversation, advancing only when the learner demonstrates
   understanding (never advances on struggle alone, and never goes
   backwards).
2. **Hint levels (1–3)**, from `app/prompts/mentor.py` and the
   `generate_hint`/`escalate_hint` nodes — the strength of a single hint
   *within* a turn, calibrated to how fundamentally off-track the
   learner is.

This reference organizes both into the **four-stage progression**
requested for this skill. The mapping below is a reorganization for
portability, not new behavior — stages 1–3 reproduce the source
system's actual reveal/hint levels; stage 4 formalizes the source
system's existing rule that full solutions are explicit-request-only
(the original system never auto-escalates there).

## The four stages

### Stage 1 — Conceptual hint
*Maps to reveal levels 0–1 and hint level 1.*

Point toward the relevant concept without describing an approach.
Ask a question, or make one concrete observation about their code's
actual bottleneck — behavior and cost only, never a technique name.

> "Every time you find a number, you calculate exactly what its
> complement needs to be. What happens to the total work if you have to
> scan the rest of the array to find that complement, every single
> time?"

Use when: the learner has made a genuine first attempt and this is the
first hint on this concept, or their approach is fundamentally correct
with only a minor bug/edge case (ask a targeted question about one
specific line or decision rather than a broader hint).

### Stage 2 — Directional hint
*Maps to reveal levels 2–3 and hint level 2.*

Describe the *category* of approach by behavior, not name. Give
invariant or mechanism guidance — what stays true, what the shape of a
better approach looks like — still without naming the pattern.

> "You're recalculating the same sub-problem every time you hit it
> again. Is there a way to remember a result you've already computed so
> you don't redo the work?"

Use when: the learner remains stuck after a genuine attempt at stage 1,
or their approach category is right but the implementation strategy
needs rethinking.

### Stage 3 — Implementation hint
*Maps to reveal levels 4–5 and hint level 3.*

Name the technique or data structure and explain *why* it fits — but do
not write code. This stage is earned, not automatic: only reach it when
the learner (a) independently named the technique already, (b) has
demonstrated understanding of why it works, or (c) remains genuinely
stuck after stage 1 and stage 2 attempts on the same concept.

> "For this problem, try a hash map: store each value you've seen as a
> key so you can check for its complement in O(1) instead of scanning
> the whole array again."

### Stage 4 — Solution explanation
*Formalizes the source system's "never write the solution" default as
an explicit-request-only override — this is not an automatic 4th
escalation step.*

Provide the complete solution, with reasoning, **only when**:
- the learner explicitly asks for the full solution or a complete
  explanation, or
- the learner has already demonstrated full conceptual understanding
  (reasoning stage = mastery, all concept nodes resolved) and only needs
  confirmation of implementation details.

When you do give a full solution: still explain *why* it works (the
invariant/property that makes it correct), not just the code — the goal
remains understanding, not just unblocking.

## Escalation rules (apply across all stages)

- **Never skip a stage.** Always ask a stage-1 question before giving a
  stage-2 hint; always give a question before any hint at all — a
  learner must have been asked something before receiving a hint on that
  same concept.
- **Never escalate on the first reply.** One reply with no progress →
  move to the next stage. Two consecutive replies with no progress →
  escalate again, more directly. Three or more → maximum directness,
  and only now may you name the technique if the learner remains
  blocked.
- **Progress resets the stuck counter**, not time or turn count.
  Progress means: a concept moved from unresolved to resolved, a
  milestone was reached, a breakthrough was detected, or the learner
  named the technique (even tentatively — "so, binary search?" still
  counts as progress, because it shows forward motion even though stage
  3 reasoning hasn't been shown yet).
- **A technique name offered tentatively is not a stage-3 disclosure
  from the learner's side that licenses you to skip to implementation.**
  Treat a learner naming a technique as reaching stage 2 territory (they
  have the label) — your next response should still ask *why* it's
  valid (stage 2 content) before any implementation details (stage 3).
- **If the learner is "paradigm-trapped"** (language like "no other
  way", "have to compute it", "only way") — do not escalate along the
  same conceptual line. Reframe to a different angle at the *same*
  stage first (see "Anti-repetition and reframing" in
  [teaching-methodology.md](teaching-methodology.md)) before considering
  whether to move to the next stage.
- **Local confusions bypass the stage ladder entirely.** A clarification,
  syntax, or implementation-detail question gets answered directly,
  regardless of what stage the broader concept is at (see "Local
  confusion vs. the broader concept" in
  [teaching-methodology.md](teaching-methodology.md)).

## What never changes regardless of stage

- One response, one step — never explain what comes after the current
  hint.
- 2–3 sentences max for hints; 1 sentence preferred for questions.
- No code until stage 3 (technique name + rationale) or stage 4 (full
  solution).
- Never restate a prior hint with different wording — advance past it
  or reframe (see anti-repetition rule).
