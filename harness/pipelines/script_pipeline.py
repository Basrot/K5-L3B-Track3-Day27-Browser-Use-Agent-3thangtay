"""Mô-đun [1] — Kịch bản Playwright thuần $0 cho Tiền Sảnh & cờ chuyển quyền sang Agent (`harness/pipelines/script_pipeline.py`)."""
from __future__ import annotations

from typing import Any, Mapping

from harness.runtime.agent_dom import collect_raw, wait_dom_settled


def run_script_pipeline(page: Any, credentials: Mapping[str, Any]) -> dict[str, Any]:
    """Chỉ gửi mẫu đăng nhập quen thuộc sau khi kiểm tra đủ bốn điều khiển."""
    fallback = {
        "ok": False,
        "passed": False,
        "error_code": "NOT_FOUND",
        "fallback_to_agent": True,
        "detail": "Giao diện đăng nhập chưa sẵn sàng hoặc đã thay đổi.",
    }
    try:
        kiosk = page.get_by_role("button", name="Trạm kiểm thẻ thành viên", exact=True)
        if kiosk.count() == 1 and kiosk.is_visible():
            kiosk.click(timeout=600)
            wait_dom_settled(page, quiet_ms=80, timeout_ms=400)

        fields = {
            "member-id": "member_id",
            "member-password": "password",
            "booking-ref": "booking_code",
        }
        if not all(credentials.get(key) for key in fields.values()):
            return fallback

        # Playwright vẫn coi nút opacity:0 là visible. Dùng opacity hiệu dụng của DOM.
        raw = collect_raw(page, "login")
        visible_ids = {
            item["native_id"] for item in raw["items"]
            if float(item["opacity"]) >= 0.05
        }
        controls = {}
        for control_id in (*fields, "btn-checkin-submit"):
            control = page.locator("#" + control_id)
            if control_id not in visible_ids or control.count() != 1 or not control.is_visible():
                return fallback
            if not control.is_enabled() or (control_id in fields and not control.is_editable()):
                return fallback
            controls[control_id] = control

        if controls["member-password"].get_attribute("type") != "password":
            return fallback
        for control_id, key in fields.items():
            controls[control_id].fill(str(credentials[key]), timeout=500)
        controls["btn-checkin-submit"].click(timeout=600)
    except Exception:
        # Giao diện có thể bị dựng lại giữa lúc kiểm tra và thao tác.
        return {**fallback, "error_code": "STALE_REF"}

    return {
        "ok": True,
        "passed": True,
        "error_code": "OK",
        "fallback_to_agent": True,
        "detail": "Đã gửi biểu mẫu Tiền Sảnh bằng script.",
    }
