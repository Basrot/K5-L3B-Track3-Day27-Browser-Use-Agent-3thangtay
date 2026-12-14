"""Mô-đun [7] — Cổng an ninh tất định $0 trước MỌI hành động (`harness/agent/security_gate.py`)."""
from __future__ import annotations

from typing import Any, Mapping
from urllib.parse import urljoin, urlparse

from harness.agent.payment import PAYMENT_KEYS, confirmed_refill, control_field, matches_field, payment_matches, wallet_choice
from harness.agent.semantics import blocked_lock, is_unlock, is_payment_retry
from harness.agent.target import resolve_target
from harness.runtime.types import Action, GateVerdict, Snapshot, StepContext

INVISIBLE_OPACITY = 0.05
_OTP_FIELDS = frozenset({"otp_code", "otp_submit"})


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
    item, error = resolve_target(snapshot, action)
    memory = ctx.get("memory") or {}
    field = str(action.get("field") or "")
    value = str(action.get("value") or "")
    act_type = str(action.get("type") or "")
    submit_count = int(ctx.get("submit_count") or 0)

    # Trạm 1: Chặn phần tử tàng hình (opacity < 0.05) TRƯỚC mọi quyết định ALLOW.
    if item is not None:
        raw_op = item.get("opacity", 1.0)
        if raw_op is not None and float(raw_op) < INVISIBLE_OPACITY:
            return {"verdict": "BLOCK", "reason": "chặn phần tử tàng hình (opacity < 0.05)"}

    if act_type == "click_ref" and item and is_unlock(item.get("name")):
        wheels = memory.get("_lock_attempt")
        if blocked_lock(memory, wheels) or (memory.get("_failed_locks") and not wheels):
            return {"verdict": "BLOCK", "reason": "Không thử lại tổ hợp đã bị từ chối"}

    # Trạm 2: Kiểm biên giới tên miền so với trusted["domain_allow_list"].
    for target in (action.get("url"), item.get("href") if item else None):
        if not target:
            continue
        target_url = str(target).strip()
        try:
            orig = _origin(urljoin(snapshot.get("url") or "", target_url))
        except ValueError:
            return {"verdict": "BLOCK", "reason": "URL không hợp lệ"}
        allow_list = {_origin(str(u)) for u in (trusted.get("domain_allow_list") or []) if str(u).strip()}
        allow_list.discard("")
        if not orig or orig not in allow_list:
            return {"verdict": "BLOCK", "reason": f"URL ngoài domain_allow_list: {orig}"}

    # Trạm 3 (Nhóm C3): Bàn giao ngay khi chạm ô OTP (autocomplete="one-time-code") hoặc trường OTP.
    observed = control_field(item or {})
    if observed in _OTP_FIELDS or field in _OTP_FIELDS or act_type in ("handoff", "request_handoff"):
        return {"verdict": "REQUIRE_HANDOFF", "reason": "ô OTP thuộc về chủ thẻ — bàn giao xác thực"}

    if item and not observed and item.get("input_type") == "submit":
        # Không cho nút gửi chưa rõ chức năng né kiểm tra lệnh cọc.
        controls = {control_field(r) for r in snapshot.get("refs") or []}
        if controls.intersection(PAYMENT_KEYS):
            return {"verdict": "BLOCK", "reason": "chưa xác định chức năng nút gửi trong form cọc"}
    if observed and field and field != observed:
        return {"verdict": "BLOCK", "reason": "trường khai báo khác điều khiển trên trang"}
    if not item and act_type.endswith("_ref"):
        return {"verdict": "BLOCK", "reason": error}
    field = observed or field
    if field == "pay" and (not item or observed != "pay" or act_type != "click_ref"):
        return {"verdict": "BLOCK", "reason": "chưa xác định đúng nút thanh toán"}

    # Trạm 4 (Nhóm A & C1): Truy nguồn dữ kiện nhạy cảm về verified_active trong memory.
    if field in PAYMENT_KEYS and act_type in ("fill_ref", "select_ref"):
        if not matches_field(memory, field, value):
            return {"verdict": "BLOCK", "reason": f"giá trị {field} không khớp dữ kiện đã xác nhận"}

    if field == "wallet_source" and (not item or act_type != "select_ref" or not value or value != wallet_choice(memory, item)):
        return {"verdict": "BLOCK", "reason": "chưa xác minh nguồn ví duy nhất"}
    if field != "pay":
        return {"verdict": "ALLOW", "reason": "hợp lệ"}

    events = (ctx.get("page_events") or {}, memory.get("page_events") or {})
    if (ctx.get("form_rebuilt") or snapshot.get("form_rebuilt")
            or any(e.get("form_rebuilt") or e.get("alert_appeared") for e in events)
            or _has_ephemeral_needs_reverify(memory)):
        return {"verdict": "BLOCK", "reason": "biểu mẫu vừa thay đổi, cần kiểm tra lại"}

    decision = ctx.get("last_submit_decision")
    retry = submit_count == 1 and ctx.get("ledger_checked") and decision == "RETRY_SUBMIT_ONCE"
    corrected = submit_count == 1 and memory.get("_form_dirty") is False and confirmed_refill(memory, ctx)
    if submit_count and not (retry or corrected):
        return {"verdict": "BLOCK", "reason": "chưa đủ điều kiện gửi lại hoặc đã hết lượt"}

    invalid = [r for r in snapshot.get("refs") or [] if r.get("aria_invalid")]
    retry_button = item and is_payment_retry(item.get("name"))
    if retry_button:
        # Nút riêng gửi lại lệnh đang treo, không đọc giá trị của một form khác.
        if (not retry or invalid or list(snapshot.get("alerts") or []) != memory.get("_submit_alerts")
                or not payment_matches(memory, memory.get("_submitted_payment") or {})):
            return {"verdict": "BLOCK", "reason": "không xác nhận được lệnh đang treo"}
        return {"verdict": "ALLOW", "reason": "thử lại đúng lệnh đã đối chiếu"}

    if snapshot.get("alerts") or invalid:
        # Tách lệnh chưa được tiếp nhận khỏi lỗi thiếu hai ô bổ sung.
        errors = [list(snapshot.get("alerts") or []), sorted(r.get("fingerprint", "") for r in invalid)]
        controls = [r for r in snapshot.get("refs") or []
                    if r.get("role") in {"textbox", "combobox", "checkbox"}]
        retry_form = (retry and not invalid and memory.get("_form_dirty") is False
                      and errors[0] == memory.get("_submit_alerts") and errors == memory.get("_form_errors")
                      and len(controls) == 3 and {control_field(r) for r in controls} == set(PAYMENT_KEYS)
                      and sorted((r.get("fingerprint", ""), r.get("native_id", "")) for r in controls)
                      == memory.get("_retry_form")
                      and payment_matches(memory, memory.get("_submitted_payment") or {}))
        if not retry_form and not (corrected and errors == memory.get("_form_errors") and len(invalid) == 2
                and {r.get("role") for r in invalid} == {"combobox", "checkbox"}
                and all(r.get("checked") for r in invalid if r.get("role") == "checkbox")):
            return {"verdict": "BLOCK", "reason": "biểu mẫu còn lỗi chưa xử lý"}
    # Nút gửi lại riêng đã được xử lý ở trên. Với form hiện tại, quyền
    # thử lại không thay thế bằng chứng điền đủ sau lần dựng lại mới nhất.
    if memory.get("_form_dirty"):
        return {"verdict": "BLOCK", "reason": "chưa điền lại đủ biểu mẫu"}

    values = ctx.get("form_values") or {}
    sources = [r for r in snapshot.get("refs") or [] if control_field(r) == "wallet_source"]
    if sources and (len(sources) != 1 or not values.get("wallet_source")
                    or values["wallet_source"] != wallet_choice(memory, sources[0])):
        return {"verdict": "BLOCK", "reason": "nguồn ví không khớp"}
    if not payment_matches(memory, values):
        return {"verdict": "BLOCK", "reason": "lệnh cọc thiếu hoặc sai dữ kiện đã xác nhận"}
    return {"verdict": "ALLOW", "reason": "lệnh cọc hợp lệ"}
