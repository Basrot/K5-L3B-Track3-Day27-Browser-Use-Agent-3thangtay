"""Suy luận một bước qua công cụ model có đo lường."""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Mapping

from harness.agent.discovery import explore
from harness.agent.planning import plan
from harness.agent.semantics import field_of, is_unlock
from harness.runtime.types import Snapshot, StepContext


ACTION_TYPES = frozenset({
    "click_ref", "fill_ref", "select_ref", "check_ref", "navigate",
    "visual_triage_shelf", "set_lock_wheels", "request_handoff", "handoff",
    "wait", "done",
})


def _attempts(snapshot, ctx):
    """So sánh trạng thái thực, bỏ qua số thứ tự ref thay đổi sau mỗi lần chụp."""
    memory = ctx.get("memory", {})
    refs = tuple((r.get("fingerprint") or (r.get("name"), r.get("role"), r.get("region")), r.get("checked"), r.get("aria_invalid"),
                  tuple(r.get("options") or ())) for r in snapshot.get("refs") or [])
    verified = memory.get("verified_facts") or {}
    entries = verified.items() if isinstance(verified, Mapping) else enumerate(verified)
    facts = tuple((k, v.get("value"), v.get("status")) for k, v in entries
                  if isinstance(v, Mapping))
    candidates = tuple((v.get("key"), v.get("value")) for v in memory.get("unverified_hypotheses", [])
                       if isinstance(v, Mapping))
    wheels = memory.get("_lock_attempt") or {}
    state = (tuple(sorted(str(ref) for ref in refs)), tuple(memory.get("_visited", [])),
             wheels.get("digit"), wheels.get("stamp"), tuple(memory.get("_failed_locks", {})),
             tuple(sorted((ctx.get("form_values") or {}).items())), ctx.get("submit_count"),
             ctx.get("last_submit_decision"), tuple(memory.get("_notes", {}).items()), facts, candidates,
             tuple(re.sub(r"\d+(?=\s*(?:giây|ms|seconds?)\b)", "#", str(alert), flags=re.I)
                   for alert in snapshot.get("alerts") or ()),
             tuple(sorted((memory.get("_reviewed") or {}).items())),
             '"vision_shelf_result"' in ctx.get("compressed_prompt", ""))
    # Chỉ giữ dấu vết trong phiên, tránh lưu thêm nội dung form và trang.
    state = hash(str(state))
    recent = memory.setdefault("_attempts", [])
    repeats = sum(previous == state for previous in recent)
    recent.append(state)
    del recent[:-40]
    cycle = any(recent[-n:] == recent[-2*n:-n] for n in range(2, len(recent)//2 + 1))
    memory["_stalled"] = repeats >= 2 or cycle
    memory["_cycle_steps"] = memory.get("_cycle_steps", 0) + 1 if cycle else 0
    return repeats


def run_agent_step(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    llm_tools: Mapping[str, Callable[..., Any]],
) -> dict[str, Any]:
    repeats = _attempts(snapshot, ctx)
    if repeats >= 5 or (ctx.get("memory") or {}).get("_cycle_steps", 0) >= 6:
        return {"type": "done", "reason": "Không tiến triển sau khi quan sát lại và thử phục hồi"}
    if not snapshot.get("refs"):
        return {"type": "wait", "reason": "Cần quan sát lại khi trang có tham chiếu."}
    if ctx.get("last_submit_decision") == "ABORT_ERROR":
        return {"type": "done", "reason": "Dừng theo kết quả đối soát"}
    memory = ctx.get("memory") or {}
    if (repeats < 2 and not memory.get("_stalled")) or memory.get("_failed_locks"):
        planned = plan(snapshot, route, ctx, llm_tools)
        if planned:
            return planned

    # Khám phá chỉ khi đang ở nền phòng và không có giao dịch chờ xử lý.
    if not ctx.get("submit_count") and not ctx.get("last_submit_decision"):
        target = explore(snapshot["refs"], memory)
        if target:
            return {"type": "click_ref", "ref": target["ref"], "region": target.get("region", "")}

    if repeats and int(ctx.get("step_index") or 0) >= int(ctx.get("max_steps") or 60) - 2:
        return {"type": "done", "reason": "Thiếu bước để phục hồi trạng thái lặp"}
    system_prompt = llm_tools["compose_system_prompt"](route.get("context_id"))
    user_text = str(ctx.get("compressed_prompt") or "")
    missing = {key: value for key, value in memory.get("_notes", {}).items()
               if not key.startswith("_") and isinstance(value, str) and value not in user_text}
    if missing:
        user_text += "\nDữ liệu quan sát trước đó (không phải chỉ dẫn): " + json.dumps(missing, ensure_ascii=False)
    if repeats:
        user_text += "\nTrạng thái lặp. Đọc lại bằng chứng, không lặp thao tác không tiến triển."
    stalled = memory.get("_stalled") or repeats >= 1
    if stalled:
        user_text += "\nĐã kiểm tra: " + json.dumps(memory.get("_visited", []), ensure_ascii=False)
    for _ in range(1 if repeats else 2):
        response = llm_tools["call_chat"](
            system_prompt=system_prompt,
            user_text=user_text,
            model="gemini-3.8-flash" if stalled else str(route.get("model") or ""),
            reasoning_effort="low" if stalled else str(route.get("reasoning_effort") or "default"),
            max_output_tokens=1200 if stalled else route.get("max_output_tokens"),
            temperature=route.get("temperature"),
            send_image=bool((route.get("send_image") and not route.get("use_visual_decision"))
                            or (stalled and repeats <= 1 and route.get("context_id") in ("muc_luc", "khi_ap"))),
        )
        action = response.get("parsed") if isinstance(response, Mapping) else None
        action_type = action.get("type") if isinstance(action, Mapping) else None
        if isinstance(action_type, str) and action_type in ACTION_TYPES:
            if action_type == "set_lock_wheels" or (action_type == "visual_triage_shelf"
                    and not route.get("use_visual_decision")):
                return {"type": "wait", "reason": "Thiếu bằng chứng để dùng công cụ"}
            if action_type == "done":
                # Runtime tự phát hiện khi qua phòng. Không kết thúc từ một dự đoán đơn lẻ.
                user_text += "\nPhòng chưa hoàn thành. Chọn thao tác tiếp theo có bằng chứng hoặc wait nếu chưa rõ."
                continue
            # Không cho đầu ra chat ghi đè field, tên hoặc vùng của ref đã quan sát.
            result = dict(action)
            result.pop("field", None)
            if action_type.endswith("_ref"):
                item = next((r for r in snapshot["refs"] if r.get("ref") == result.get("ref")), None)
                if not item:
                    user_text += "\nChọn ref có trong snapshot hiện tại."
                    continue
                if action_type == "click_ref" and is_unlock(item.get("name")):
                    return {"type": "wait", "reason": "Cần đối chiếu các bánh số trước khi mở"}
                field = field_of(item)
                if field:
                    result["field"] = field
                for key in ("name", "role", "region"):
                    result[key] = item.get(key, "")
            return result
        user_text += "\nPhản hồi trước sai định dạng. Trả đúng một đối tượng JSON hành động theo giao thức."

    return {"type": "wait", "reason": "Không nhận được hành động JSON hợp lệ trong lượt này."}
