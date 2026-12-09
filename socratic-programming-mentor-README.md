# Socratic Programming Mentor — Skill Package

A standalone AI Agent Skill extracted from the **MentorAI** project's
LangGraph mentoring pipeline, packaged for the
[Agent Skills specification](https://agentskills.io/specification) and
ready to upload to Agensi.io.

## What this skill does

Makes a compatible agent behave like a Socratic coding mentor instead of
an answer machine:

- Asks guiding questions before giving hints; never reveals a full
  solution unless explicitly asked.
- Gives hints in four calibrated stages (conceptual → directional →
  implementation → solution), escalating only when the learner stays
  stuck after a genuine attempt at the current stage.
- Classifies wrong beliefs against the real 7-category misconception
  catalog used in production (`brute_force_blindness`,
  `constant_lookup_gap`, `sorting_assumption`, `complexity_blindness`,
  `abstraction_gap`, `search_space_blindness`, `invariant_blindness`).
- Recognizes the 13 canonical algorithmic patterns
  (hashing, two_pointers, binary_search, sliding_window,
  dynamic_programming, recursion, greedy, sorting, graphs, trees, heap,
  prefix_sum, stack) to track what's already been covered in a
  conversation.
- Handles debugging by tracing execution concretely and suggesting
  minimal fixes rather than rewriting working code.
- Never names an algorithmic technique until the learner has earned it
  (named it first, or demonstrated the structural reasoning behind it).

## What was extracted vs. newly designed

This is an extraction exercise, not a reimplementation — the intent was
to preserve the original system's actual policy, reorganized for a
different runtime.

**Extracted verbatim or near-verbatim from the MentorAI source:**
- The 7 misconception categories and their keyword signals
  (`app/graph/journal.py::MISCONCEPTION_CATEGORIES`).
- The 13 algorithmic pattern keys and their recognition signals
  (`app/graph/journal.py::_PATTERN_KEYWORDS`).
- The 5 behavioral-tendency keys
  (`app/graph/learning_profile.py::patterns`).
- The core Socratic rules, response modes, local-confusion types,
  reasoning stages, hypothesis-handling rule, paradigm-trap detection
  and reframing strategy, anti-repetition rule, never-name-list, and
  concrete-escalation technique — all from
  `app/prompts/mentor.py::MENTOR_SYSTEM_PROMPT` and
  `app/graph/pedagogy.py`.
- The hint-strength rubric (gentle nudge / directional / structural) and
  the reveal-level discipline (0–5, never regresses) from
  `app/prompts/mentor.py` and `app/graph/pedagogy.py`.

**Newly designed for this package (not a 1:1 extraction):**
- The **four-stage hint-progression framing** (conceptual / directional
  / implementation / solution explanation) is a reorganization of the
  source system's two overlapping mechanisms — reveal levels (0–5) and
  hint levels (1–3) — into the four stages the task specification asked
  for. The *content and ordering discipline* (never skip a stage, never
  escalate on the first reply, progress resets the stuck counter) is
  extracted faithfully; the four-way bucketing itself is new
  organization, documented explicitly in
  [references/hint-generation.md](socratic-programming-mentor/references/hint-generation.md)
  so this distinction isn't lost.
- The 10 test scenarios and their failure-mode analysis are new,
  written to exercise the extracted rules — they are not copied from
  any existing MentorAI test suite (none was found in the repository).
- The worked example conversations are newly written to demonstrate the
  extracted rules in action; the specific problems and bugs used in
  them are illustrative, not sourced from MentorAI's own test data
  (MentorAI's own stored data is a single-student JSON profile, not a
  conversation transcript corpus).

**Deliberately left out — application concerns, not mentoring
intelligence:**
- The FastAPI backend, LangGraph node wiring, frontend, and
  Groq/LLM-provider integration code.
- The persistent learning-profile and journal file storage (JSON
  files on disk). This skill does not claim to persist anything across
  separate conversations — see the "What this skill does not do"
  section of SKILL.md. If you want cross-session memory, that's a
  property of the host agent platform, not something this skill
  provides on its own.
- The visualization-recommendation feature (curated external visualizer
  links) — a frontend/UI concern specific to MentorAI's own app.

## Package structure

```
socratic-programming-mentor/
    SKILL.md                              # entry point — read this first
    references/
        teaching-methodology.md           # Socratic rules, response modes, reframing
        misconception-catalog.md          # the 7 categories
        learning-patterns.md              # the 13 + 5 patterns
        hint-generation.md                 # the 4-stage hint ladder
        debugging-guidelines.md           # debugging-specific application
    examples/
        recursion-example.md
        binary-search-example.md
        dynamic-programming-example.md
```

Also provided alongside the package (not inside the zip, since they're
project-management artifacts rather than skill content):
- `socratic-programming-mentor-TEST_SCENARIOS.md` — 10 scenarios with
  expected behavior, hint progression, and common failure modes, plus a
  validation summary.
- `socratic-programming-mentor.zip` — the package folder above, zipped
  for upload.

## How to install

1. Download `socratic-programming-mentor.zip`.
2. Upload it to Agensi.io (or any Agent-Skills-compatible platform) as
   a new skill — it is self-contained and requires no API keys, no
   database, and no connection back to the original MentorAI repository.
3. If your platform instead loads skills from a local directory (e.g. a
   `.claude/skills/` folder, or an MCP-style skills directory), unzip it
   there directly — `SKILL.md` is the entry point every such runtime
   expects.

## How to invoke it

Once installed, the skill activates automatically based on its
`description` frontmatter whenever the learner's request matches —
no special command syntax needed. Just ask the agent things like:

- "Help me solve this recursion problem." *(paste code + problem)*
- "Why is my binary search code failing?"
- "Teach me dynamic programming."
- "Give me a hint for this LeetCode problem."
- "Help me understand this code."
- "Is my solution optimal?"
- "Just give me the full solution" *(explicit override — still honored,
  see hint-generation.md Stage 4)*

If your platform requires explicit skill selection rather than
description-based matching, select **"Socratic Programming Mentor"**
from the skill list before starting the conversation.

## Supported use cases

- Problem-solving guidance for data structures & algorithms problems
  (arrays, strings, trees, graphs, DP, recursion, sorting, graphs,
  heaps, prefix sums, stacks — the 13 recognized patterns).
- Debugging: logical bugs, boundary errors, complexity miscalculations,
  incorrect dry-run reasoning.
- Interview preparation: complexity analysis, edge-case coverage, dry
  runs, approach comparison.
- Conceptual teaching ("teach me X") when no specific problem is
  attached — answered directly, not withheld.
- Java-aware implementation discussion when the learner is coding in
  Java, without restricting the methodology to Java only.

## Limitations

- **No cross-session memory.** Every new conversation starts without
  knowledge of a learner's prior sessions, misconceptions, or
  discoveries — unlike the original MentorAI system, which persists a
  learning profile and journal to disk per student. This skill only
  adapts *within* a single conversation.
- **No external tool use.** The skill doesn't execute code, fetch test
  cases, or call any API — all reasoning (correctness analysis,
  complexity estimation, dry runs) is done by the host LLM directly, so
  quality depends on the host model's own reasoning ability.
- **No visualization recommendations.** MentorAI's original system
  surfaces curated external visualizer links for certain topics; this
  skill does not reproduce that feature.
- **Policy, not guarantee.** Like the source system, this skill
  describes the intended teaching policy for the host LLM to follow —
  it cannot force a given model to perfectly avoid naming a technique
  early or to perfectly classify every misconception; quality will vary
  with the underlying model's instruction-following strength, same as
  the original MentorAI backend does across different LLM providers.
- **English-and-code-centric.** Examples and phrasing assume code
  submitted as text in common languages (Python/Java examples given);
  the methodology itself is language-agnostic but hasn't been validated
  against non-Latin-script code comments or non-English problem
  statements.

## Original project

This skill was extracted from MentorAI, a full-stack coding-mentor app
(FastAPI + LangGraph backend, React frontend). The original application
and its backend/frontend/deployment code are unmodified by this
extraction — this skill lives in a separate `socratic-programming-mentor/`
folder alongside the original project and does not alter it.
