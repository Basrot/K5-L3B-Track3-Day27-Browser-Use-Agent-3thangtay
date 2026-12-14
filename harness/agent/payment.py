"""Quy tắc đối chiếu dùng chung cho bộ nhớ và cổng an ninh."""
from __future__ import annotations

import re
from typing import Any, Mapping

PAYMENT_KEYS = {
    "artifact_stamp": "selected_stamp",
    "receiver": "wallet_receiver",
    "amount": "deposit_amount",
}


def matches_field(memory: Mapping[str, Any], field: str, value: Any) -> bool:
    facts = memory.get("verified_facts")
    if not isinstance(facts, Mapping) or field not in PAYMENT_KEYS:
        return False
    fact = facts.get(PAYMENT_KEYS[field])
    if not isinstance(fact, Mapping) or fact.get("status") not in {"verified_active", "verified"}:
        return False
    expected = str(fact.get("value") or "").strip()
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
