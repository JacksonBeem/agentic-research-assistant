from __future__ import annotations

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from backend.agents.analysis_agents import (
    competitive_mapper_node,
    fact_checker_node,
    tech_analyst_node,
    trend_spotter_node,
)
from backend.agents.discovery_agents import (
    academic_finder_node,
    deep_reader_node,
    web_scout_node,
)
from backend.agents.output_agents import citation_manager_node, report_writer_node
from backend.agents.supervisor import supervisor_node
from backend.graph.edges import VALID_AGENTS, route_to_agent
from backend.graph.state import ResearchState

_GRAPH = None


def build_graph():
    graph = StateGraph(ResearchState)

    graph.add_node("supervisor", supervisor_node)
    graph.add_node("web_scout", web_scout_node)
    graph.add_node("deep_reader", deep_reader_node)
    graph.add_node("academic_finder", academic_finder_node)
    graph.add_node("tech_analyst", tech_analyst_node)
    graph.add_node("fact_checker", fact_checker_node)
    graph.add_node("trend_spotter", trend_spotter_node)
    graph.add_node("competitive_mapper", competitive_mapper_node)
    graph.add_node("report_writer", report_writer_node)
    graph.add_node("citation_manager", citation_manager_node)

    graph.set_entry_point("supervisor")

    route_map = {agent: agent for agent in VALID_AGENTS}
    route_map[END] = END
    graph.add_conditional_edges("supervisor", route_to_agent, route_map)

    for agent in VALID_AGENTS:
        graph.add_edge(agent, "supervisor")

    return graph.compile(checkpointer=MemorySaver())


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH
