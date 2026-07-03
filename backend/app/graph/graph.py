# ─────────────────────────────────────────────────────────────────────────────
# Agentic mentor graph — wires the router and action nodes into a looping graph.
#
# ── Why this topology makes the system agentic ───────────────────────────────
# The previous graph was a LINEAR pipeline: A→B→C→D→END. Every request
# followed the same path regardless of what the student submitted.
#
# This graph is a LOOP with a dynamic router (Phase 6 — 10 nodes):
#
#   START → process_input → router_agent ←────────────────────────────────────┐
#                                │                                              │
#   ┌────────────────────────────┼──────────────────────────────────────┐      │
#   │                            │                                      │      │
#   CODE_ANALYSIS    INTUITION_ANALYSIS    ASK_GUIDING_QUESTION         │      │
#   analyze_code     analyze_intuition     guide_with_question          │      │
#        │                 │                       │                    │      │
#        └─────────────────┴───────────────────────┘                    │      │
#                          │                                             │      │
#   ┌─────────────────────────────────────────────────────────────┐     │      │
#   │                  │                  │           │           │     │      │
#   ASSESS_DISCOVERY  GENERATE_HINT  ESCALATE_HINT  REFLECTION  UPDATE_PROFILE│
#   assess_discovery  generate_hint  escalate_hint  reflect     update_profile │
#        │                 │               │           │               │       │
#        └─────────────────┴───────────────┴───────────┴───────────────┘       │
#                                         │                                     │
#                                   (loop back) ──────────────────────────────-┘
#                                         │
#                                    END_SESSION
#                                         │
#                                       [END]
#
# ── Edge types ────────────────────────────────────────────────────────────────
#   add_edge(START, "process_input")
#     Unconditional: always start here.
#
#   add_conditional_edges("process_input", _route_after_validation, {...})
#     First gate: if validation fails → END immediately.
#     If ok → router_agent. No LLM called for invalid inputs.
#
#   add_conditional_edges("router_agent", _route_from_router, {...})
#     The agentic edge. The router wrote next_action to state; this edge
#     reads it and dispatches to the matching node or END.
#     This edge is evaluated EVERY cycle — that's what creates the loop.
#
#   add_edge(action_node, "router_agent") — for each of the 8 action nodes
#     Creates the loop-back. After any action node completes, control
#     always returns to router_agent for the next routing decision.
#     No action node is "terminal" — only router_agent can terminate by
#     choosing END_SESSION.
#
# ── Phase 6 additions ────────────────────────────────────────────────────────
#   assess_discovery    — checks if student independently discovered a concept
#   guide_with_question — Socratic question without revealing answer
#   update_profile      — persists session learning data before END_SESSION
# ─────────────────────────────────────────────────────────────────────────────

from langgraph.graph import END, START, StateGraph

from app.graph.nodes import (
    analyze_code,
    analyze_combined,
    analyze_intuition,
    assess_discovery,
    escalate_hint,
    generate_hint,
    guide_with_question,
    process_input,
    reflect,
    router_agent,
    update_profile,
)
from app.graph.state import MentorState


# ── Edge 1: validation gate ───────────────────────────────────────────────────

def _route_after_validation(state: MentorState) -> str:
    """
    Runs once, immediately after process_input.
    Short-circuits to END on validation error — prevents all LLM calls for
    obviously invalid inputs and surfaces a clean error message.
    """
    return "end" if state.get("error") else "router_agent"


# ── Edge 2: the agentic dispatch edge ────────────────────────────────────────

def _route_from_router(state: MentorState) -> str:
    """
    Runs after EVERY router_agent cycle — this is what creates the loop.

    Reads next_action that router_agent just wrote to state, validates it
    against the known action set, and returns the routing key used by
    add_conditional_edges' path_map below.

    Returning "END_SESSION" here maps to END via the path_map, terminating
    the loop. Returning any other action routes to the corresponding node,
    which will then loop back to router_agent again.
    """
    action = state.get("next_action", "END_SESSION")
    valid = {
        "ANALYZE_COMBINED",
        "CODE_ANALYSIS",
        "INTUITION_ANALYSIS",
        "ASK_GUIDING_QUESTION",
        "ASSESS_DISCOVERY",
        "GENERATE_HINT",
        "ESCALATE_HINT",
        "REFLECTION",
        "UPDATE_PROFILE",
        "END_SESSION",
    }
    # Fail safe: unknown action → END_SESSION rather than a KeyError on the path_map
    return action if action in valid else "END_SESSION"


# ── Graph factory ─────────────────────────────────────────────────────────────

def build_mentor_graph():
    """
    Compile the agentic mentor graph.

    compile() is called once at startup inside LangGraphMentorService.__init__.
    It validates the full topology (every edge target exists, no orphan nodes)
    and returns a CompiledStateGraph with .ainvoke() / .stream() methods.
    """
    graph = StateGraph(MentorState)

    # ── Register all nodes ────────────────────────────────────────────────────
    graph.add_node("process_input",      process_input)
    graph.add_node("router_agent",       router_agent)       # runs every cycle
    graph.add_node("analyze_code",       analyze_code)
    graph.add_node("analyze_intuition",  analyze_intuition)
    graph.add_node("analyze_combined",   analyze_combined)   # parallel: code + intuition
    graph.add_node("assess_discovery",   assess_discovery)   # Phase 6
    graph.add_node("guide_with_question", guide_with_question)  # Phase 6
    graph.add_node("generate_hint",      generate_hint)
    graph.add_node("escalate_hint",      escalate_hint)
    graph.add_node("reflect",            reflect)
    graph.add_node("update_profile",     update_profile)     # Phase 6

    # ── Entry ─────────────────────────────────────────────────────────────────
    graph.add_edge(START, "process_input")

    # ── Edge: validation gate (runs once) ─────────────────────────────────────
    graph.add_conditional_edges(
        "process_input",
        _route_after_validation,
        {
            "end":          END,
            "router_agent": "router_agent",
        },
    )

    # ── Edge: agentic dispatch (runs every router cycle) ──────────────────────
    # The path_map keys must exactly match what _route_from_router returns.
    # LangGraph validates this at compile time — a typo here is caught immediately.
    graph.add_conditional_edges(
        "router_agent",
        _route_from_router,
        {
            "ANALYZE_COMBINED":     "analyze_combined",
            "CODE_ANALYSIS":        "analyze_code",
            "INTUITION_ANALYSIS":   "analyze_intuition",
            "ASK_GUIDING_QUESTION": "guide_with_question",
            "ASSESS_DISCOVERY":     "assess_discovery",
            "GENERATE_HINT":        "generate_hint",
            "ESCALATE_HINT":        "escalate_hint",
            "REFLECTION":           "reflect",
            "UPDATE_PROFILE":       "update_profile",
            "END_SESSION":          END,
        },
    )

    # ── Loop-back edges: every action node returns to the router ──────────────
    # None of these nodes are terminal — only the router can end the session.
    for action_node in [
        "analyze_code",
        "analyze_combined",
        "analyze_intuition",
        "assess_discovery",
        "guide_with_question",
        "generate_hint",
        "escalate_hint",
        "reflect",
        "update_profile",
    ]:
        graph.add_edge(action_node, "router_agent")

    return graph.compile()
