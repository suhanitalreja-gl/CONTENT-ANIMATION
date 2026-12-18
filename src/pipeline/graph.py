"""The whole pipeline as one LangGraph graph.

intake -> research_prompt -> research (x providers, parallel) -> research_gather -> reconcile
  -> segment_plan -> gate1 --approved--> build_segment (x segments, parallel) -> build_gather
  -> checks -> gate2 --approved--> END
        gate1 --rejected--> segment_plan (with the reviewer notes)
        gate2 --notes--> build_segment (only the segments with notes) -> ...
"""

from langgraph.graph import END, START, StateGraph

from pipeline.core.state import PipelineState
from pipeline.phase1_knowledge.step1_intake.intake import intake_node
from pipeline.phase1_knowledge.step3_reconcile.reconcile import reconcile_node
from pipeline.phase1_knowledge.step2_research.research import (
    ResearchTask, fan_out_research, research_gather_node, research_node, research_prompt_node,
)
from pipeline.phase2_content.step2_build.build import (
    BuildTask, build_gather_node, build_segment_node, fan_out_builds,
)
from pipeline.phase2_content.step1_plan.plan import gate1_node, segment_plan_node
from pipeline.phase2_content.step3_review.review import checks_node, gate2_node


def after_gate1(state: PipelineState):
    if state.gate1 and state.gate1.approved:
        return fan_out_builds(state)
    return "segment_plan"


def after_gate2(state: PipelineState):
    if state.gate2 and state.gate2.approved:
        return END
    return fan_out_builds(state)


def _add_phase1(g: StateGraph) -> None:
    g.add_node("intake", intake_node)
    g.add_node("research_prompt", research_prompt_node)
    g.add_node("research", research_node, input_schema=ResearchTask)
    g.add_node("research_gather", research_gather_node)
    g.add_node("reconcile", reconcile_node)
    g.add_edge(START, "intake")
    g.add_edge("intake", "research_prompt")
    g.add_conditional_edges("research_prompt", fan_out_research, ["research"])
    g.add_edge("research", "research_gather")
    g.add_edge("research_gather", "reconcile")


def build_phase1_graph():
    """Phase 1 only (no gates, no checkpointer). Used by the scheduled refresh."""
    g = StateGraph(PipelineState)
    _add_phase1(g)
    g.add_edge("reconcile", END)
    return g.compile()


def build_graph(checkpointer=None):
    g = StateGraph(PipelineState)
    _add_phase1(g)

    # Phase 2: content
    g.add_node("segment_plan", segment_plan_node)
    g.add_node("gate1", gate1_node)
    g.add_node("build_segment", build_segment_node, input_schema=BuildTask)
    g.add_node("build_gather", build_gather_node)
    g.add_node("checks", checks_node)
    g.add_node("gate2", gate2_node)

    g.add_edge("reconcile", "segment_plan")
    g.add_edge("segment_plan", "gate1")
    g.add_conditional_edges("gate1", after_gate1, ["build_segment", "segment_plan"])
    g.add_edge("build_segment", "build_gather")
    g.add_edge("build_gather", "checks")
    g.add_edge("checks", "gate2")
    g.add_conditional_edges("gate2", after_gate2, ["build_segment", END])

    return g.compile(checkpointer=checkpointer)
