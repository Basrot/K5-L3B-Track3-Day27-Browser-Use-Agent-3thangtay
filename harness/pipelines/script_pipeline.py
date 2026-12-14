"""Mô-đun [1] — Kịch bản Playwright thuần $0 cho Tiền Sảnh & cờ chuyển quyền sang Agent (`harness/pipelines/script_pipeline.py`)."""
from __future__ import annotations

import re
from typing import Any, Mapping

from harness.agent.semantics import field_of, fold, matches
from harness.runtime.agent_dom import collect_raw, wait_dom_settled


def _label_controls(page, items):
    """Chỉ dùng mẫu có nhãn mã tường minh và đúng một nút gửi cùng vùng."""
    visible = [r for r in items if float(r["opacity"]) >= 0.05]
    boxes = [r for r in visible if r["role"] == "textbox"]
    submits = [r for r in visible if r["role"] == "button" and r["input_type"] == "submit"]
    if len(boxes) != 3 or len(submits) != 1 or len({r["region"] for r in boxes + submits}) != 1:
        return {}
    submit = submits[0]["accessible_name"]
    if not re.fullmatch(r"tiếp tục|(?:xác nhận )?đăng nhập|xác thực(?: danh tính)?|"
                        r"kiểm tra (?:thẻ|thông tin|danh tính)|vào kho|đối chiếu|ghi danh", fold(submit)):
        return {}
    controls = {"btn-checkin-submit": page.get_by_role("button", name=submit, exact=True)}
    for item in boxes:
        label = item["accessible_name"]
        field = field_of({**item, "name": label})
        if field == "password":
            control = page.get_by_label(label, exact=True)
        elif item.get("input_type") in ("", "text", "search"):
            name = fold(label)
            if re.fullmatch(r"định danh khách(?: hàng)?|số thẻ cá nhân|"
                            r"(?:(?:số )?thẻ |tài khoản |số hiệu |định danh )?(?:bạn đọc|hội viên|độc giả|thành viên)", name):
                field = "member_id"
            elif re.fullmatch(r"số (?:lượt|phiên) (?:đăng ký|đặt lịch)|"
                              r"(?:số )?(?:phiếu hẹn|lịch hẹn|(?:đặt|giữ) chỗ|booking)|(?:mã|số) (?:tham chiếu )?cuộc hẹn", name):
                field = "booking"
            elif field not in ("member_id", "booking") or not re.match(r"^(mã|id) ", name):
                return {}
            if item.get("autocomplete") == "one-time-code":
                return {}
            control = page.get_by_role("textbox", name=label, exact=True)
        else:
            return {}
        key = {"member_id": "member-id", "booking": "booking-ref", "password": "member-password"}[field]
        controls[key] = control
    return controls if len(controls) == 4 else {}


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
        fields = {
            "member-id": "member_id",
            "member-password": "password",
            "booking-ref": "booking_code",
        }
        if not all(credentials.get(key) for key in fields.values()):
            return fallback

        # Playwright vẫn coi nút opacity:0 là visible. Dùng opacity hiệu dụng của DOM.
        raw = collect_raw(page, "login")
        if raw.get("busy") or raw.get("pending_fetch"):
            return fallback
        kiosks = [r["accessible_name"] for r in raw["items"] if r["role"] == "button"
                  and matches("login", r["accessible_name"]) and float(r["opacity"]) >= 0.05]
        if len(kiosks) > 1:
            return fallback
        name = kiosks[0] if kiosks else "Trạm kiểm thẻ thành viên"
        kiosk = page.get_by_role("button", name=name, exact=True)
        count = kiosk.count()
        if count:
            candidates = [it for it in raw["items"] if it["role"] == "button" and it["accessible_name"] == name]
            if (count != 1 or len(candidates) != 1 or float(candidates[0]["opacity"]) < 0.05
                    or not kiosk.is_visible() or not kiosk.is_enabled()):
                return fallback
            kiosk.click(timeout=600)
            if not wait_dom_settled(page, quiet_ms=80, timeout_ms=400).get("settled"):
                return {**fallback, "error_code": "TIMEOUT"}
            raw = collect_raw(page, "login")
            if raw.get("busy") or raw.get("pending_fetch"):
                return fallback
        visible_ids = {
            item["native_id"] for item in raw["items"]
            if float(item["opacity"]) >= 0.05
        }
        ids = (*fields, "btn-checkin-submit")
        if set(ids) <= visible_ids:
            controls = {key: page.locator("#" + key) for key in ids}
        else:
            controls = _label_controls(page, raw["items"])
            if not controls:
                return fallback
        for control_id, control in controls.items():
            if control.count() != 1 or not control.is_visible():
                return fallback
            if not control.is_enabled() or (control_id in fields and not control.is_editable()):
                return fallback

        if controls["member-password"].get_attribute("type") != "password":
            return fallback
        for control_id, key in fields.items():
            controls[control_id].fill(str(credentials[key]), timeout=500)
        controls["btn-checkin-submit"].click(timeout=600)
    except Exception as exc:
        # Giao diện có thể bị dựng lại giữa lúc kiểm tra và thao tác.
        code = "TIMEOUT" if type(exc).__name__ == "TimeoutError" else "STALE_REF"
        return {**fallback, "error_code": code}

    return {
        "ok": True,
        "passed": True,
        "error_code": "OK",
        "fallback_to_agent": True,
        "detail": "Đã gửi biểu mẫu Tiền Sảnh bằng script.",
    }
