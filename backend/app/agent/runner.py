"""The agent loop: ask the model, run the tools it asks for, repeat until it answers.

    question -> model -> tool calls? -> run tools -> results -> model -> ... -> answer

Every step is recorded in `trace` so the UI can show *how* the answer was reached
(which tools, with which inputs), which is what makes the answer checkable.
"""

from dataclasses import dataclass, field
from typing import Any

from app.agent.tools import Tool, build_tools, to_text
from app.errors import AppError
from app.llm.base import LLMProvider, Message
from app.ontology import Ontology
from app.seed.generate import TODAY

MAX_STEPS = 8

SYSTEM_PROMPT = f"""You are SoleGraph, an operations assistant for a shoe factory in Busan.
Today is {TODAY.isoformat()}. Answer in the user's language (usually Korean).

How to work:
- Base every claim on tool results. Never invent IDs, numbers or dates.
- Prefer the analysis tools (supplier_delay_impact, defect_root_cause) for "what if" and
  "why" questions; use search_documents to cite the relevant procedure (with its 문서번호).
- Root-cause results are suspects ranked by statistics, not proof. Say so.
- You may propose actions with propose_action when the evidence and the procedure support
  it. Proposals are not applied until a person approves them; tell the user that.
- Finish with a short answer: findings, evidence (IDs, numbers), recommended next step.
"""


@dataclass
class AgentResult:
    answer: str
    trace: list[dict[str, Any]] = field(default_factory=list)
    proposed_actions: list[int] = field(default_factory=list)
    steps: int = 0


async def run_agent(
    provider: LLMProvider,
    onto: Ontology,
    question: str,
    history: list[Message] | None = None,
    tools: dict[str, Tool] | None = None,
) -> AgentResult:
    tools = tools or build_tools(onto)
    specs = [t.spec for t in tools.values()]
    messages = [*(history or []), Message(role="user", content=question)]
    result = AgentResult(answer="")

    for step in range(1, MAX_STEPS + 1):
        result.steps = step
        response = await provider.complete(messages, system=SYSTEM_PROMPT, tools=specs)
        if not response.tool_calls:
            result.answer = response.text
            return result
        messages.append(
            Message(role="assistant", content=response.text, tool_calls=response.tool_calls)
        )
        for call in response.tool_calls:
            tool = tools.get(call.name)
            try:
                if tool is None:
                    raise AppError(f"unknown tool '{call.name}'")
                output = await tool.run(**call.arguments)
                ok = True
            except (AppError, TypeError, ValueError) as exc:
                # Bad arguments are reported back so the model can correct itself.
                output = {"error": getattr(exc, "message", str(exc))}
                ok = False
            if ok and call.name == "propose_action":
                result.proposed_actions.append(output["action_id"])
            result.trace.append(
                {
                    "tool": call.name,
                    "arguments": call.arguments,
                    "ok": ok,
                    "result_preview": to_text(output)[:300],
                }
            )
            messages.append(Message(role="tool", content=to_text(output), tool_call_id=call.id))

    result.answer = "단계 제한에 도달해 답을 마무리하지 못했어요. 질문을 더 좁혀 주세요."
    return result
