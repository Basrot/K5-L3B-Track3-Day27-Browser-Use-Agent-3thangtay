"""Mô-đun [2] — Quan sát DOM & Cây WAI-ARIA thuần túy (`harness/agent/perception.py`, 0 phụ thuộc `memory`)."""
from __future__ import annotations

from typing import Any

from harness.agent.semantics import index_shelf
from harness.agent.editions import normalize_editions
from harness.runtime.agent_dom import aria_tree, collect_raw, wait_dom_settled
from harness.runtime.types import MAX_SNAPSHOT_CHARS, RefItem, Snapshot

# Ngưỡng opacity dưới mức này được xem là phần tử tàng hình (bẫy giao diện ẩn khỏi mắt người dùng)
INVISIBLE_OPACITY = 0.05


def observe_page(page: Any, seq: int) -> Snapshot:
    """Chờ DOM ổn định, chụp lại nếu trang bắt đầu cập nhật ngay lúc đọc."""
    snap_id = f"s{seq}"
    # Runner đã chờ trước khi quan sát. Chỉ kéo dài khoảng lặng nếu lần
    # kiểm tra đầu gặp thay đổi DOM, aria-busy hoặc yêu cầu đang chạy.
    for quiet_ms in (25, 80, 80):
        state = wait_dom_settled(page, quiet_ms=quiet_ms, timeout_ms=1000)
        raw = collect_raw(page, snap_id)
        if not state.get("settled") or raw.get("busy") or raw.get("pending_fetch"):
            continue
        tree = aria_tree(page)
        # Một lần dựng lại giữa hai lần đọc có thể ghép cây AX mới với ref cũ.
        # Đọc lại cũng cập nhật bảng ref của runtime cho lần thao tác kế tiếp.
        latest = collect_raw(page, snap_id)
        if latest == raw:
            break
    else:
        # Tránh thao tác trên các ref tạm thời của biểu mẫu đang dựng lại.
        return {
            "snapshot_id": snap_id, "refs": [], "text": "", "ax_tree": "",
            "alerts": [], "statuses": ["Trang đang cập nhật, cần quan sát lại."],
            "url": str(raw.get("url") or ""),
        }

    refs: list[RefItem] = []
    for it in raw["items"]:
        opacity = float(it.get("opacity", 1.0))
        if opacity < INVISIBLE_OPACITY:
            continue
        refs.append({
            "ref": it["ref"],
            "role": it["role"],
            "name": it["accessible_name"],
            "region": it["region"],
            "in_dialog": it["in_dialog"],
            "tag": it["tag"],
            "input_type": it["input_type"],
            "native_id": it["native_id"],
            "autocomplete": it["autocomplete"],
            "aria_invalid": it["aria_invalid"],
            "described_by": it["described_by"],
            "options": it["options"],
            "checked": it["checked"],
            "href": it["href"],
            "src": it["src"],
            "opacity": opacity,
            "bbox": it["bbox"],
            "fingerprint": it["fingerprint"],
        })

    index_shelf(refs)
    return {
        "snapshot_id": snap_id,
        "refs": refs,
        "text": normalize_editions(str(raw.get("text") or ""), tree)[:MAX_SNAPSHOT_CHARS],
        "ax_tree": tree,
        "alerts": list(raw.get("alerts") or []),
        "statuses": list(raw.get("statuses") or []),
        "url": str(raw.get("url") or ""),
    }
