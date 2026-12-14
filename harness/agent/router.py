"""Chọn model và hướng dẫn theo ngữ cảnh quan sát được."""
from __future__ import annotations

import re

from harness.agent.discovery import room_hint
from harness.agent.semantics import room_for
from harness.runtime.models_catalog import cheapest_chat_model
from harness.runtime.types import ModelRoute, Snapshot, StepContext


def select_model(snapshot: Snapshot, ctx: StepContext) -> ModelRoute:
    refs = [ref for ref in snapshot.get("refs", []) if ref.get("opacity", 1.0) >= 0.05]
    images = [r for r in refs if r.get("role") == "img"]
    # Runtime chỉ gom ảnh có nhãn kết thúc bằng "vị trí N". Các kệ khác
    # cần ảnh chụp của công cụ chat, không gửi danh sách ảnh rỗng.
    slots = [re.search(r"vị trí (\d)$", r.get("name", ""), re.I) for r in images]
    numbers = [int(m[1]) for m in slots if m]
    shelf = len(images) >= 3
    use_vision = shelf and sorted(numbers) == list(range(1, len(images) + 1))
    memory = ctx.get("memory") or {}
    context = room_hint(snapshot, memory) or room_for(refs)
    if shelf and context not in ("thu_ngan", "tien_sanh", "khi_ap"):
        context = "muc_luc"
    model = cheapest_chat_model()
    effort = "none"
    reason = "Chỉ gọi chat khi chưa đủ bằng chứng để chọn thao tác."
    upgrade = ctx.get("weak_requested_upgrade") or (ctx.get("consecutive_failures") or 0) >= 2
    if refs and upgrade and ctx.get("last_error_code") not in ("STALE_REF", "AMBIGUOUS_TARGET"):
        model, effort, reason = "gemini-3.1-flash-lite", "low", "Cần suy luận thêm sau lỗi."
    if refs and (memory.get("_stalled") or memory.get("_failed_locks")):
        model, effort, reason = "gemini-3.8-flash", "low", "Đánh giá lại sau chu kỳ lặp hoặc tổ hợp bị từ chối."
    if use_vision:
        reason += " Có kệ ảnh cần phân loại bằng thị giác."

    return {
        "model": model,
        "reasoning_effort": effort,
        "max_output_tokens": 320 if effort == "none" else 1200,
        "temperature": 0.0,
        "send_image": shelf and context == "muc_luc",
        "use_visual_decision": use_vision and context == "muc_luc",
        "context_id": context,
        "reason": reason,
    }
