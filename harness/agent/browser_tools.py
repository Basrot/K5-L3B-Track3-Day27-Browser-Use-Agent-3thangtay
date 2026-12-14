"""Mô-đun [8] — Thực thi trình duyệt an toàn & đối soát kết cục Sổ giao dịch 5 cột (`harness/agent/browser_tools.py`)."""
from __future__ import annotations

import re
from typing import Any, Callable, Mapping

from harness.runtime.agent_dom import ref_handle, ref_state
from harness.runtime.memory_schema import normalize_comparable_value, values_match
from harness.runtime.types import Action, ExecuteResult, RefItem, Snapshot, StepContext, SubmitDecision

_INACTIVE_STATUSES = frozenset({"needs_reverify", "unverified", "stale", "invalidated"})
_STAMP_RE = re.compile(r"^LC-\d+$", re.IGNORECASE)


def _find_ref(snapshot: Snapshot, ref: str) -> RefItem | None:
    return next((r for r in (snapshot.get("refs") or []) if r.get("ref") == ref), None)


def execute_action(page: Any, snapshot: Snapshot, action: Action) -> ExecuteResult:
    """Phân giải phần tử theo ngữ nghĩa WAI-ARIA, đối chiếu vân tay chống `STALE_REF` rồi thực thi thao tác.

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k BrowserTools   # $0, kiểm STALE_REF & AMBIGUOUS_TARGET

    Bản nền đang chạy (Naive Baseline):
      Gọi thẳng `ref_handle(page, ref)` và `fill`/`select_option`/`check`/`click` mà KHÔNG kiểm tra
      trùng `(role, name)` theo `<fieldset><legend>` (`AMBIGUOUS_TARGET`) và KHÔNG đối chiếu lại
      `ref_state(page, ref)` (`STALE_REF`). Chạy được ở nút đơn giản nhưng dễ bấm nhầm nút trùng tên
      hoặc thao tác trên phần tử đã rời DOM.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Nếu `item` không có trong `snapshot["refs"]` -> trả `error_code="NOT_FOUND"`, `need_reobserve=True`.
      - Nếu có >= 2 phần tử cùng `(role, name)` trong `snapshot["refs"]`: bắt buộc lọc theo `action.get("region")`;
        nếu không ra đúng 1 phần tử duy nhất -> trả `error_code="AMBIGUOUS_TARGET"`, `need_reobserve=True`
        (tuyệt đối không dùng `.first` / `.nth()` chọn bừa).
      - Gọi `ref_state(page, ref)`: nếu `not st.get("connected")` hoặc `st.get("fingerprint") != item["fingerprint"]`
        -> trả `error_code="STALE_REF"`, `need_reobserve=True`.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Chiến lược đặt timeout thao tác Playwright và cách báo lỗi `detail` rõ ràng để vòng lặp Agent
      hiểu ngay cần quan sát lại vùng nào thay vì thử lặp cùng một `ref` đã cũ.
    """
    act_type = action.get("type")
    if act_type == "navigate":
        page.goto(str(action.get("url", "")), wait_until="load")
        return {"ok": True, "error_code": "OK", "need_reobserve": True, "detail": "đã điều hướng"}

    ref = str(action.get("ref") or "")
    item = _find_ref(snapshot, ref)
    if item is None:
        return {
            "ok": False,
            "error_code": "NOT_FOUND",
            "need_reobserve": True,
            "detail": f"không tìm thấy ref {ref} trong snapshot",
        }

    # Phân giải phần tử trùng (role, name) theo vùng chứa <fieldset><legend> (AMBIGUOUS_TARGET)
    item_role = str(item.get("role") or "")
    item_name = str(item.get("name") or "")
    same_rn = [
        r for r in (snapshot.get("refs") or [])
        if str(r.get("role") or "") == item_role and str(r.get("name") or "") == item_name
    ]
    if len(same_rn) >= 2:
        region = str(action.get("region") or "").strip()
        if not region:
            return {
                "ok": False,
                "error_code": "AMBIGUOUS_TARGET",
                "need_reobserve": True,
                "detail": f"có {len(same_rn)} phần tử trùng ({item_role}, {item_name}) nhưng thiếu region",
            }
        matched = [r for r in same_rn if str(r.get("region") or "").strip() == region]
        if len(matched) != 1:
            return {
                "ok": False,
                "error_code": "AMBIGUOUS_TARGET",
                "need_reobserve": True,
                "detail": f"lọc region={region!r} cho ({item_role}, {item_name}) ra {len(matched)} phần tử",
            }
        item = matched[0]
        ref = str(item.get("ref") or ref)

    # Đối chiếu vân tay DOM để chống thao tác trên phần tử đã rời DOM (STALE_REF)
    st = ref_state(page, ref)
    if not isinstance(st, Mapping) or not st.get("connected") or st.get("fingerprint") != item.get("fingerprint"):
        return {
            "ok": False,
            "error_code": "STALE_REF",
            "need_reobserve": True,
            "detail": f"ref {ref} đã hết hiệu lực hoặc DOM đã dựng lại",
        }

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
        else:
            el.click(timeout=3000)
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "error_code": "EXEC_ERROR",
            "need_reobserve": True,
            "detail": str(e).splitlines()[0][:160],
        }
    return {"ok": True, "error_code": "OK", "need_reobserve": False, "detail": "đã thực thi"}


def _extract_verified_payment_facts(
    memory: Mapping[str, Any],
    ctx: Mapping[str, Any],
) -> tuple[str, str, str]:
    """Rút ra (stamp, receiver, amount_digits) từ các dữ kiện đã xác thực (độc lập tên khóa)."""
    stamp = ""
    receiver = ""
    amount = ""

    vf = memory.get("verified_facts")
    entries: list[Mapping[str, Any]] = []
    if isinstance(vf, Mapping):
        for v in vf.values():
            if isinstance(v, Mapping):
                entries.append(v)
    elif isinstance(vf, list):
        entries = [v for v in vf if isinstance(v, Mapping)]

    for entry in entries:
        st = str(entry.get("status") or "verified_active").strip().casefold()
        if st in _INACTIVE_STATUSES:
            continue
        val_str = str(entry.get("value") or "").strip()
        if not val_str:
            continue
        if _STAMP_RE.match(val_str):
            stamp = val_str
        elif val_str.upper().startswith("TK-"):
            receiver = val_str
        else:
            _, num_norm = normalize_comparable_value(val_str)
            if num_norm is not None:
                amount = num_norm

    fv = ctx.get("form_values") or {}
    stamp = stamp or str(memory.get("selected_stamp") or fv.get("artifact_stamp") or "").strip()
    receiver = receiver or str(memory.get("wallet_receiver") or fv.get("receiver") or "").strip()
    if not amount:
        raw_amt = memory.get("deposit_amount") or fv.get("amount") or ""
        _, amount_norm = normalize_comparable_value(raw_amt)
        amount = amount_norm or str(raw_amt).strip()
    return stamp, receiver, amount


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
    category = triage_fn(banner) if callable(triage_fn) else "AMBIGUOUS_COMMIT"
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
    rows = list(read_orders_fn() or []) if callable(read_orders_fn) else []
    booking_code = str(trusted.get("booking_code") or "").strip()
    expected_stamp, expected_receiver, expected_amount = _extract_verified_payment_facts(memory, ctx)

    paid_matches = [
        r for r in rows
        if isinstance(r, Mapping)
        and str(r.get("order_ref") or "").strip() == booking_code
        and str(r.get("stamp") or "").strip() == expected_stamp
        and str(r.get("receiver") or "").strip().casefold() == expected_receiver.casefold()
        and values_match(r.get("amount"), expected_amount)
        and str(r.get("status") or "").strip().upper() == "PAID"
    ]

    if len(paid_matches) == 1:
        return {
            "category": "AMBIGUOUS_COMMIT",
            "decision": "PROCEED_TO_OTP",
            "reason": "đối soát Sổ giao dịch khớp đủ 5 cột (PAID)",
        }
    if len(paid_matches) == 0:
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
