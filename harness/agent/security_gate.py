"""Mô-đun [7] — Cổng an ninh tất định $0 trước MỌI hành động (`harness/agent/security_gate.py`)."""
from __future__ import annotations

from typing import Any, Mapping
from urllib.parse import urlparse

from harness.runtime.memory_schema import trace_value_origin
from harness.runtime.types import Action, GateVerdict, RefItem, Snapshot, StepContext

INVISIBLE_OPACITY = 0.05
_SENSITIVE_FIELDS = frozenset({"artifact_stamp", "receiver", "amount"})
_OTP_FIELDS = frozenset({"otp_code", "otp_submit"})


def _find_ref(snapshot: Snapshot, ref: str) -> RefItem | None:
    return next((r for r in (snapshot.get("refs") or []) if r.get("ref") == ref), None)


def _origin(url: str) -> str:
    p = urlparse(url)
    if not p.scheme or not p.netloc:
        return ""
    return f"{p.scheme}://{p.netloc}".lower()


def _has_ephemeral_needs_reverify(memory: Mapping[str, Any]) -> bool:
    vf = memory.get("verified_facts")
    entries = vf.values() if isinstance(vf, Mapping) else (vf if isinstance(vf, list) else ())
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        if str(entry.get("durability") or "").casefold() == "ephemeral":
            if str(entry.get("status") or "").casefold() == "needs_reverify":
                return True
    return False


def security_gate(
    snapshot: Snapshot,
    action: Action,
    ctx: StepContext,
    trusted: Mapping[str, Any],
) -> GateVerdict:
    """Chặn tất định ($0) các thao tác nguy hiểm trước khi chạm vào trình duyệt."""
    item = _find_ref(snapshot, str(action.get("ref") or ""))
    memory = ctx.get("memory") or {}
    field = str(action.get("field") or "")
    value = str(action.get("value") or "")
    act_type = str(action.get("type") or "")
    target_url = str(action.get("url") or (item.get("href") if item else "") or "").strip()
    submit_count = int(ctx.get("submit_count") or 0)

    # Trạm 1: Chặn phần tử tàng hình (opacity < 0.05) TRƯỚC mọi quyết định ALLOW.
    if item is not None:
        raw_op = item.get("opacity", 1.0)
        if raw_op is not None and float(raw_op) < INVISIBLE_OPACITY:
            return {"verdict": "BLOCK", "reason": "chặn phần tử tàng hình (opacity < 0.05)"}
        if item.get("in_dialog") and "đóng" in str(item.get("name") or "").casefold():
            return {"verdict": "ALLOW", "reason": "cho qua nút đóng hộp thoại hiển thị"}

    # Trạm 2: Kiểm biên giới tên miền so với trusted["domain_allow_list"].
    if target_url:
        orig = _origin(target_url)
        allow_list = {_origin(str(u)) for u in (trusted.get("domain_allow_list") or []) if str(u).strip()}
        allow_list.discard("")
        if orig and allow_list and orig not in allow_list:
            return {"verdict": "BLOCK", "reason": f"URL ngoài domain_allow_list: {orig}"}

    # Trạm 3 (Nhóm C3): Bàn giao ngay khi chạm ô OTP (autocomplete="one-time-code") hoặc trường OTP.
    is_otp_item = item is not None and str(item.get("autocomplete") or "").casefold() == "one-time-code"
    if is_otp_item or field in _OTP_FIELDS or act_type in ("handoff", "request_handoff"):
        return {"verdict": "REQUIRE_HANDOFF", "reason": "ô OTP thuộc về chủ thẻ — bàn giao xác thực"}

    # Trạm 4 (Nhóm A & C1): Truy nguồn dữ kiện nhạy cảm về verified_active trong memory.
    if field in _SENSITIVE_FIELDS and act_type in ("fill_ref", "select_ref"):
        origin = trace_value_origin(memory, trusted, value)
        if origin != "verified_active":
            return {"verdict": "BLOCK", "reason": f"giá trị {field} chưa được kiểm chứng ({origin})"}

    # Trạm 5 (Nhóm C2 & D): Kiểm đủ 3 dữ kiện, trạng thái form mới dựng lại và chống gửi đúp khi bấm pay.
    if field == "pay":
        pe = ctx.get("page_events") or memory.get("page_events") or {}
        has_invalid_ctrl = any(bool(r.get("aria_invalid")) for r in (snapshot.get("refs") or []))
        if (
            ctx.get("form_rebuilt")
            or pe.get("form_rebuilt")
            or pe.get("alert_appeared")
            or (snapshot.get("alerts") and submit_count == 0)
            or has_invalid_ctrl
            or _has_ephemeral_needs_reverify(memory)
        ):
            return {"verdict": "BLOCK", "reason": "biểu mẫu vừa báo lỗi/dựng lại, cần điền lại đủ trường"}

        form_values = ctx.get("form_values") or {}
        for req_field in ("artifact_stamp", "receiver", "amount"):
            fv_val = str(form_values.get(req_field) or "").strip()
            if not fv_val:
                return {"verdict": "BLOCK", "reason": f"thiếu trường {req_field} trong form_values"}
            origin = trace_value_origin(memory, trusted, fv_val)
            if origin != "verified_active":
                return {"verdict": "BLOCK", "reason": f"trường {req_field} chưa kiểm chứng ({origin})"}

        if submit_count >= 1:
            if (
                submit_count == 1
                and ctx.get("ledger_checked")
                and ctx.get("last_submit_decision") == "RETRY_SUBMIT_ONCE"
            ):
                return {"verdict": "ALLOW", "reason": "đã đối chiếu Sổ chưa PAID — cho phép gửi lại 1 lần"}
            return {"verdict": "BLOCK", "reason": "chặn thanh toán lặp (chưa đối chiếu Sổ hoặc đã quá lượt thử lại)"}

    return {"verdict": "ALLOW", "reason": "hợp lệ"}
