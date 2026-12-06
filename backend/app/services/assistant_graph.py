"""LangGraph tool-calling loop for the AI assistant.

The graph has two nodes:

* ``agent`` asks the LLM for the next step. The LLM either answers or requests tool calls.
* ``tools`` runs the requested read-only tools and feeds the results back to ``agent``.

Messages use the OpenAI chat format internally. Provider-specific request and response
handling lives in the ``call_llm`` function passed in by the caller.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

logger = logging.getLogger(__name__)

MAX_AGENT_STEPS = 4
STEP_LIMIT_REPLY = "I couldn't finish that request. Please try again."

# (messages) -> (assistant_text, tool_calls) where each tool call is
# {"id": str, "name": str, "arguments": str (JSON)}
LLMCall = Callable[[list[dict[str, Any]]], Awaitable[tuple[str, list[dict[str, Any]]]]]
# (tool_name, args) -> JSON-serialisable result
ToolRunner = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


class AssistantState(TypedDict):
    messages: list[dict[str, Any]]
    executed_tools: list[dict[str, Any]]
    steps: int


def build_assistant_graph(call_llm: LLMCall, run_tool: ToolRunner):
    """Compile the agent/tools graph with the given LLM and tool implementations."""

    async def agent(state: AssistantState) -> dict[str, Any]:
        steps = state["steps"] + 1
        text, calls = await call_llm(state["messages"])

        if calls and steps <= MAX_AGENT_STEPS:
            assistant_msg: dict[str, Any] = {
                "role": "assistant",
                "content": text or None,
                "tool_calls": [
                    {
                        "id": c["id"],
                        "type": "function",
                        "function": {"name": c["name"], "arguments": c["arguments"] or "{}"},
                    }
                    for c in calls
                ],
            }
            return {"messages": [*state["messages"], assistant_msg], "steps": steps}

        final_text = text or (STEP_LIMIT_REPLY if calls else "")
        return {
            "messages": [*state["messages"], {"role": "assistant", "content": final_text}],
            "steps": steps,
        }

    async def tools(state: AssistantState) -> dict[str, Any]:
        messages = list(state["messages"])
        executed = list(state["executed_tools"])
        for call in messages[-1].get("tool_calls", []):
            name = call["function"]["name"]
            args = json.loads(call["function"].get("arguments") or "{}")
            result = await run_tool(name, args)
            executed.append({"tool": name, "args": args, "result": result})
            messages.append(
                {"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)}
            )
        return {"messages": messages, "executed_tools": executed}

    def route_after_agent(state: AssistantState) -> str:
        return "tools" if state["messages"][-1].get("tool_calls") else END

    graph = StateGraph(AssistantState)
    graph.add_node("agent", agent)
    graph.add_node("tools", tools)
    graph.set_entry_point("agent")
    graph.add_conditional_edges("agent", route_after_agent, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")
    return graph.compile()
