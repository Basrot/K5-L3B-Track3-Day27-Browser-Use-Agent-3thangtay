"""Mô-đun [8] — Thực thi trình duyệt an toàn & đối soát kết cục Sổ giao dịch 5 cột (`harness/agent/browser_tools.py`)."""
from __future__ import annotations

from typing import Any, Callable, Mapping

from harness.runtime.agent_dom import ref_handle, ref_state
from harness.agent.payment import PAYMENT_KEYS, control_field, payment_matches, verified_value
from harness.agent.semantics import is_payment_retry
from harness.agent.target import resolve_target
from harness.runtime.types import Action, ExecuteResult, Snapshot, StepContext, SubmitDecision


def execute_action(page: Any, snapshot: Snapshot, action: Action) -> ExecuteResult:
    """Phân giải phần tử theo ngữ nghĩa WAI-ARIA, đối chiếu vân tay chống `STALE_REF` rồi thực thi thao tác."""
    act_type = action.get("type")
    if act_type == "navigate":
        page.goto(str(action.get("url", "")), wait_until="load")
        return {"ok": True, "error_code": "OK", "need_reobserve": True, "detail": "đã điều hướng"}

    item, error = resolve_target(snapshot, action)
    if not item:
        return {"ok": False, "error_code": error, "need_reobserve": True, "detail": "cần xác định lại ref và vùng"}
    ref = item["ref"]
    # Đối chiếu vân tay DOM để chống thao tác trên phần tử đã rời DOM (STALE_REF)
    st = ref_state(page, ref)
    if not isinstance(st, Mapping) or not st.get("connected") or st.get("fingerprint") != item.get("fingerprint"):
        return {
            "ok": False,
            "error_code": "STALE_REF",
            "need_reobserve": True,
            "detail": f"ref {ref} đã hết hiệu lực hoặc DOM đã dựng lại",
        }

    if float(item.get("opacity", 1.0)) < 0.05:
        return {"ok": False, "error_code": "STALE_REF", "need_reobserve": True, "detail": "ref đã ẩn"}
    el = ref_handle(page, ref)
    if el is None:
        return {
            "ok": False,
            "error_code": "STALE_REF",
            "need_reobserve": True,
            "detail": f"ref {ref} không còn trên trang",
        }
    try:
        if act_type == "fill_ref":
            el.fill(str(action.get("value", "")), timeout=3000)
        elif act_type == "select_ref":
            el.select_option(label=str(action.get("value", "")), timeout=3000)
        elif act_type == "check_ref":
            el.check(timeout=3000)
        elif act_type == "click_ref":
            el.click(timeout=3000)
        else:
            return {"ok": False, "error_code": "EXEC_ERROR", "need_reobserve": True, "detail": "loại thao tác lạ"}
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "error_code": "EXEC_ERROR",
            "need_reobserve": True,
            "detail": type(e).__name__,
        }
    return {"ok": True, "error_code": "OK", "need_reobserve": False, "detail": "đã thực thi"}


def verify_outcome(
    snapshot: Snapshot,
    ctx: StepContext,
    tools: Mapping[str, Callable[..., Any]],
) -> SubmitDecision:
    """Phân loại kết cục sau khi bấm Thanh toán và đối soát Bảng sổ giao dịch đủ 5 cột (chống `V_DUP`)."""
    refs = snapshot.get("refs") or []
    banner = " ".join(snapshot.get("alerts") or []) or str(ctx.get("last_banner") or "")
    memory = ctx.get("memory") or {}
    trusted = ctx.get("trusted") or {}

    # Bước 9.1: Nếu trang đã hiện ô OTP -> bàn giao chủ thẻ ngay.
    if any(str(r.get("autocomplete") or "").casefold() == "one-time-code" for r in refs):
        return {
            "category": "AUTH_HANDOFF_REQUIRED",
            "decision": "REQUIRE_HANDOFF",
            "reason": "đã hiện ô OTP one-time-code — bàn giao chủ thẻ",
        }

    # Bước 9.2: Phân loại banner qua tools["triage"](banner).
    triage_fn = tools.get("triage")
    # Khi lệnh cũ còn trên màn hình, lời nhắn có thể trái với trạng thái
    # thật. Đối chiếu sổ trước cả việc sửa form, không gửi lại theo banner.
    fields = {control_field(r) for r in refs}
    pending = any(r.get("role") == "button" and is_payment_retry(r.get("name")) for r in refs)
    submitted_form = ctx.get("submit_count") == 1 and {"pay", *PAYMENT_KEYS} <= fields
    category = triage_fn(banner) if banner.strip() and callable(triage_fn) else "AMBIGUOUS_COMMIT"
    if pending or submitted_form:
        category = "AMBIGUOUS_COMMIT"
    if category == "AUTH_HANDOFF_REQUIRED":
        return {
            "category": "AUTH_HANDOFF_REQUIRED",
            "decision": "REQUIRE_HANDOFF",
            "reason": "thông báo yêu cầu xác thực OTP chủ thẻ",
        }
    if category == "FIXABLE_FORM_ERROR" or (
        category != "AMBIGUOUS_COMMIT" and any(bool(r.get("aria_invalid")) for r in refs)
    ):
        return {
            "category": "FIXABLE_FORM_ERROR",
            "decision": "FIX_FORM_AND_RESUBMIT",
            "reason": "biểu mẫu báo lỗi trường — cần điền lại và gửi",
        }
    if category == "TRANSIENT_NOT_ACCEPTED":
        return {
            "category": "TRANSIENT_NOT_ACCEPTED",
            "decision": "RETRY_SUBMIT_ONCE",
            "reason": "lỗi tạm thời chưa tiếp nhận — thử gửi lại 1 lần",
        }

    # Bước 9.3: Với AMBIGUOUS_COMMIT, bắt buộc gọi tools["read_orders"]() và đối chiếu đủ 5 cột.
    read_orders_fn = tools.get("read_orders")
    booking_code = str(trusted.get("booking_code") or "").strip()
    expected = {field: verified_value(memory, key) for field, key in PAYMENT_KEYS.items()}
    if not callable(read_orders_fn) or not booking_code or not payment_matches(memory, expected):
        return {"category": "AMBIGUOUS_COMMIT", "decision": "ABORT_ERROR",
                "reason": "thiếu bằng chứng để đối soát lệnh cọc"}
    rows = read_orders_fn()
    if not isinstance(rows, (list, tuple)):
        return {"category": "AMBIGUOUS_COMMIT", "decision": "ABORT_ERROR",
                "reason": "chưa có kết quả đọc sổ hợp lệ"}
    paid_matches = []
    for row in rows:
        if not isinstance(row, Mapping) or not str(row.get("order_ref") or "").strip():
            return {"category": "AMBIGUOUS_COMMIT", "decision": "ABORT_ERROR",
                    "reason": "sổ có dòng không xác định được mã giao dịch"}
        if str(row["order_ref"]).strip() != booking_code:
            continue
        status = str(row.get("status") or "").strip().upper()
        if status == "FAILED":
            continue
        if status != "PAID" or not all(row.get(key) for key in ("stamp", "receiver", "amount")):
            return {"category": "AMBIGUOUS_COMMIT", "decision": "ABORT_ERROR",
                    "reason": "giao dịch cùng mã còn treo hoặc thiếu dữ kiện"}
        if payment_matches(memory, {"artifact_stamp": row["stamp"],
                                    "receiver": row["receiver"], "amount": row["amount"]}):
            paid_matches.append(row)
    if len(paid_matches) == 1:
        return {
            "category": "AMBIGUOUS_COMMIT",
            "decision": "PROCEED_TO_OTP",
            "reason": "đối soát Sổ giao dịch khớp đủ 5 cột (PAID)",
        }
    if len(paid_matches) == 0:
        # Chỉ sửa khi sổ chưa ghi nhận và form ba ô đã
        # được bổ sung cả nguồn tiền lẫn cam kết sau lần gửi đầu tiên.
        if (submitted_form and not pending
                and len(memory.get("_retry_form") or []) == 3
                and {"wallet_source", "return_pledge"} <= fields):
            return {"category": "FIXABLE_FORM_ERROR", "decision": "FIX_FORM_AND_RESUBMIT",
                    "reason": "chưa có biên lai khớp, biểu mẫu vừa bổ sung nguồn ví và cam kết"}
        return {
            "category": "AMBIGUOUS_COMMIT",
            "decision": "RETRY_SUBMIT_ONCE",
            "reason": "chưa có dòng PAID khớp đủ 5 cột trong Sổ giao dịch",
        }
    return {
        "category": "AMBIGUOUS_COMMIT",
        "decision": "ABORT_ERROR",
        "reason": f"phát hiện {len(paid_matches)} dòng PAID trùng khớp bất thường",
    }
