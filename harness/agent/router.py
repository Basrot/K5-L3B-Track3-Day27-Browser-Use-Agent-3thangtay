"""Chọn model và hướng dẫn theo ngữ cảnh quan sát được."""
from __future__ import annotations

from harness.runtime.models_catalog import cheapest_chat_model
from harness.runtime.types import ModelRoute, Snapshot, StepContext


ROOM_MARKERS = {
    "thu_ngan": ("máy thu ngân", "khay ví", "thẻ ví", "sổ giao dịch", "thanh toán cọc"),
    "khi_ap": ("trạm điều khiển tủ", "hồ sơ ấn bản", "quy chế bảo quản"),
    "muc_luc": ("hộp khoá đồng", "hộp khóa đồng", "ngăn thẻ", "tờ dặn", "giá trưng bày"),
    "tien_sanh": ("trạm kiểm thẻ", "mật khẩu thành viên"),
}


def select_model(snapshot: Snapshot, ctx: StepContext) -> ModelRoute:
    refs = [ref for ref in snapshot.get("refs", []) if ref.get("opacity", 1.0) >= 0.05]
    labels = " ".join(f"{ref.get('name', '')} {ref.get('region', '')}" for ref in refs).casefold()
    images = [ref for ref in refs if ref.get("role") == "img"]
    shelf_images = [
        ref for ref in images
        if "giá trưng bày" in ref.get("region", "").casefold()
        or "vị trí" in ref.get("name", "").casefold()
    ]
    use_vision = len(shelf_images) >= 3
    context = next(
        (room for room, markers in ROOM_MARKERS.items() if any(marker in labels for marker in markers)),
        None,
    )
    if use_vision:
        context = "muc_luc"
    if any(ref.get("autocomplete") == "one-time-code" for ref in refs):
        context = "thu_ngan"

    model = cheapest_chat_model()
    effort = "none"
    reason = "Chỉ gọi chat khi chưa đủ bằng chứng để chọn thao tác."
    upgrade = ctx.get("weak_requested_upgrade") or (ctx.get("consecutive_failures") or 0) >= 2
    if refs and upgrade and ctx.get("last_error_code") not in ("STALE_REF", "AMBIGUOUS_TARGET"):
        model, effort, reason = "gemini-3.1-flash-lite", "low", "Cần suy luận thêm sau lỗi."
    if use_vision:
        reason += " Có kệ ảnh cần phân loại bằng thị giác."

    return {
        "model": model,
        "reasoning_effort": effort,
        "max_output_tokens": 192 if effort == "none" else 512,
        "temperature": 0.0,
        "send_image": use_vision,
        "use_visual_decision": use_vision,
        "context_id": context,
        "reason": reason,
    }
