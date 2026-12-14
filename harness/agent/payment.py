"""Quy tắc đối chiếu dùng chung cho bộ nhớ và cổng an ninh."""
from __future__ import annotations

import re
from typing import Any, Mapping

PAYMENT_KEYS = {
    "artifact_stamp": "selected_stamp",
    "receiver": "wallet_receiver",
    "amount": "deposit_amount",
}


def control_field(item: Mapping[str, Any]) -> str:
    """Xác định trường từ chính phần tử mà Gate sẽ cho phép thao tác."""
    name = str(item.get("name") or "").casefold()
    role = item.get("role")
    if item.get("autocomplete") == "one-time-code":
        return "otp_code"
    if role == "button":
        if "thanh toán cọc" in name or "thử thanh toán lại" in name:
            return "pay"
        if "otp" in name and "biên lai" not in name:
            return "otp_submit"
    if role == "combobox":
        if "mã tem" in name:
            return "artifact_stamp"
        if "nguồn ví" in name:
            return "wallet_source"
    if role in ("textbox", "spinbutton"):
        if "tài khoản nhận" in name:
            return "receiver"
        if "số tiền" in name:
            return "amount"
    if role == "checkbox" and "cam kết" in name:
        return "return_pledge"
    return ""


def verified_value(memory: Mapping[str, Any], key: str) -> str:
    facts = memory.get("verified_facts")
    fact = facts.get(key) if isinstance(facts, Mapping) else None
    if not isinstance(fact, Mapping) or fact.get("status") not in {"verified_active", "verified"}:
        return ""
    return str(fact.get("value") or "").strip()


def matches_field(memory: Mapping[str, Any], field: str, value: Any) -> bool:
    if field not in PAYMENT_KEYS:
        return False
    expected = verified_value(memory, PAYMENT_KEYS[field])
    actual = str(value or "").strip()
    if field == "amount":
        # Chỉ bỏ dấu phân nhóm hàng nghìn, không biến số âm hoặc số thập phân thành tiền cọc.
        pattern = r"[0-9]+(?:[., \u00a0][0-9]{3})*"
        if not all(re.fullmatch(pattern, s) for s in (actual, expected)):
            return False
        return re.sub(r"\D", "", actual) == re.sub(r"\D", "", expected)
    return bool(expected) and actual == expected


def payment_matches(memory: Mapping[str, Any], values: Mapping[str, Any]) -> bool:
    return all(matches_field(memory, field, values.get(field)) for field in PAYMENT_KEYS)


def confirmed_refill(memory: Mapping[str, Any], ctx: Mapping[str, Any]) -> bool:
    values = ctx.get("form_values") or {}
    return (
        ctx.get("last_submit_decision") == "FIX_FORM_AND_RESUBMIT"
        and bool(str(values.get("wallet_source") or "").strip())
        and values.get("return_pledge") == "1"
        and payment_matches(memory, values)
    )
