"""Suy luận một bước qua công cụ model có đo lường."""
from __future__ import annotations

from typing import Any, Callable, Mapping

from harness.runtime.types import Snapshot, StepContext


ACTION_TYPES = frozenset({
    "click_ref", "fill_ref", "select_ref", "check_ref", "navigate",
    "visual_triage_shelf", "set_lock_wheels", "request_handoff", "handoff",
    "wait", "done",
})


def run_agent_step(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    llm_tools: Mapping[str, Callable[..., Any]],
) -> dict[str, Any]:
    if not snapshot.get("refs"):
        return {"type": "wait", "reason": "Cần quan sát lại khi trang có tham chiếu."}

    system_prompt = llm_tools["compose_system_prompt"](route.get("context_id"))
    user_text = str(ctx.get("compressed_prompt") or "")
    for _ in range(2):
        response = llm_tools["call_chat"](
            system_prompt=system_prompt,
            user_text=user_text,
            model=str(route.get("model") or ""),
            reasoning_effort=str(route.get("reasoning_effort") or "default"),
            max_output_tokens=route.get("max_output_tokens"),
            temperature=route.get("temperature"),
            send_image=bool(route.get("send_image") and not route.get("use_visual_decision")),
        )
        action = response.get("parsed") if isinstance(response, Mapping) else None
        action_type = action.get("type") if isinstance(action, Mapping) else None
        if isinstance(action_type, str) and action_type in ACTION_TYPES:
            return dict(action)
        user_text += "\nPhản hồi trước sai định dạng. Trả đúng một đối tượng JSON hành động theo giao thức."

    return {"type": "wait", "reason": "Không nhận được hành động JSON hợp lệ sau hai lần gọi."}
