"""Mô-đun [3] — Chưng cất Bộ nhớ 3 ngăn thuần Python (`harness/agent/memory.py`, 0 cần trình duyệt, 0 import `perception`)."""
from __future__ import annotations

import re
from typing import Any, Mapping

from harness.runtime.memory_schema import ensure_memory_structure
from harness.runtime.types import Snapshot


def _read_page_events(memory: Mapping[str, Any], ctx: Mapping[str, Any] | None = None) -> dict[str, bool]:
    """Đọc 3 cờ chuyển trạng thái DOM khách quan (`room_changed`, `alert_appeared`, `form_rebuilt`)."""
    out = {"room_changed": False, "alert_appeared": False, "form_rebuilt": False}
    prog = memory.get("progress_log")
    sources = [
        memory.get("page_events"),
        prog.get("page_events") if isinstance(prog, Mapping) else None,
        ctx.get("page_events") if isinstance(ctx, Mapping) else None,
    ]
    for src in sources:
        if isinstance(src, Mapping):
            for k in out:
                if src.get(k):
                    out[k] = True
    return out


def _put_unverified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    step: int,
    exact_text: str = "",
    channel: str = "dom_text",
) -> None:
    """Ghi một quan sát/ứng viên CHƯA qua xác nhận vào ngăn `unverified_hypotheses`."""
    ensure_memory_structure(memory)
    uh = memory["unverified_hypotheses"]
    uh[:] = [x for x in uh if not (isinstance(x, dict) and x.get("key") == key)]
    uh.append({
        "key": key,
        "value": value,
        "status": "unverified",
        "evidence": {"channel": channel, "exact_text": exact_text or value, "step": step},
    })


def _put_verified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    durability: str,
    channel: str,
    step: int,
    exact_text: str = "",
    status: str = "verified_active",
) -> None:
    """Ghi một dữ kiện ĐÃ XÁC THỰC vào ngăn `verified_facts` (`durability`: `"durable"` | `"ephemeral"`)."""
    ensure_memory_structure(memory)
    ev: dict[str, Any] = {"channel": channel, "step": step}
    if exact_text:
        ev["exact_text"] = exact_text
    memory["verified_facts"][key] = {
        "key": key,
        "value": value,
        "durability": durability,
        "status": status,
        "evidence": ev,
    }


def _read_wallet(text: str, memory: dict[str, Any], step: int) -> None:
    """Ghi cặp tài khoản và mức cọc từ cùng một thẻ ví, bỏ nhãn nút Copy."""
    if not re.search(r"\b(?:khay ví|thẻ ví|tài khoản nhận cọc chính thức)\b", text, re.I):
        return
    receiver = re.search(
        r"Tài khoản nhận cọc(?: chính thức)?(?: của Thư viện)?\s*:?\s*"
        r"(TK-[A-Z0-9-]+?)(?=Copy\b|\s|$)", text, re.I,
    )
    amount = re.search(r"Mức cọc quy định\s*:?\s*(\d+(?:[., \u00a0]\d{3})*)\s*[đ₫]", text, re.I)
    if not receiver or not amount:
        return
    _put_verified(memory, "wallet_receiver", receiver[1], durability="durable",
                  channel="dom_text", step=step, exact_text=receiver[0])
    _put_verified(memory, "deposit_amount", re.sub(r"\D", "", amount[1]), durability="durable",
                  channel="dom_text", step=step, exact_text=amount[0])


def _update_stamp(snapshot: Snapshot, memory: dict[str, Any], step: int) -> None:
    """Chỉ xác nhận tem khi có thẻ kho hoặc bằng chứng mở khóa."""
    text = str(snapshot.get("text") or "")
    statuses = "\n".join(snapshot.get("statuses") or [])
    held = re.search(r"Ấn bản đang cầm\s*:\s*(LC-\d+)\b", text, re.I)
    confirmed = re.search(r"đã mở(?: kh(?:óa|oá))? thành công.*?xác nhận ấn bản\s*:?\s*(LC-\d+)\b", statuses, re.I)
    locked = re.search(r"đang kh(?:óa|oá)|chưa mở (?:chốt )?kh(?:óa|oá)", text, re.I)

    # Trong phiên thật, runner chuyển phòng ngay sau khi chốt mở. Ghép lần
    # bấm gần nhất với số phòng đã qua và các bánh số trước lần bấm đó.
    completed = len(memory["progress_log"].get("rooms_completed") or [])
    actions = memory["tried_actions_log"]
    last = actions[-1] if actions else {}
    previous = memory.pop("_lock_attempt", None)
    stamp = ""
    if held and not locked:
        stamp = held[1]
        channel, evidence = "dom_text", held[0]
    elif confirmed and not locked:
        stamp = confirmed[1]
        channel, evidence = "status", confirmed[0]
    elif (
        previous and completed > previous["completed"] and last.get("ok")
        and last.get("action_type") == "click_ref"
        and re.search(r"Mở chốt kh(?:óa|oá)", last.get("name", ""), re.I)
    ):
        stamp = previous["stamp"]
        channel, evidence = "action_result", last["name"]
        # Chốt mở xác nhận cả ba bánh. Bằng chứng này vẫn đúng khi số
        # bước DOM được đánh lại từ 1 ở phòng tiếp theo.
        _put_verified(memory, "drawer_digit", previous["digit"], durability="durable",
                      channel=channel, step=step, exact_text=evidence)
    elif not locked and re.search(r"hộp kh(?:óa|oá) đồng\s*:?\s*đã mở kh(?:óa|oá) thành công", text, re.I):
        for item in memory["unverified_hypotheses"]:
            if isinstance(item, dict) and item.get("key") == "selected_stamp":
                stamp = item["value"]
                channel, evidence = "action_result", "Đã mở khóa thành công"
                break

    if stamp:
        _put_verified(memory, "selected_stamp", stamp, durability="durable",
                      channel=channel, step=step, exact_text=evidence)
        memory["selected_stamp"] = stamp
        candidates = memory["unverified_hypotheses"]
        candidates[:] = [item for item in candidates if not isinstance(item, dict) or item.get("key") != "selected_stamp"]
        return

    book = re.search(r"(?:Gáy sách in mã tem\s*:|Tem lưu chiểu in trên gáy\s*·\s*vị trí\s*\d+)\s*(LC-\d+)\b", text, re.I)
    if book:
        _put_unverified(memory, "selected_stamp", book[1], step=step, exact_text=book[0])

    wheels = dict(re.findall(r'status "Bánh số (\d+)": "?(\d)"?', snapshot.get("ax_tree") or ""))
    if all(index in wheels for index in ("1", "2", "3")):
        memory["_lock_attempt"] = {
            "completed": completed,
            "digit": wheels["1"],
            "stamp": "LC-" + wheels["2"] + wheels["3"],
        }


def _update_form(snapshot: Snapshot, memory: dict[str, Any], events: dict[str, bool]) -> None:
    """Đánh dấu form lỗi và chỉ tính những lần điền thành công sau lỗi."""
    refs = snapshot.get("refs") or []
    log = memory["tried_actions_log"]
    invalid = bool(snapshot.get("alerts")) or any(item.get("aria_invalid") for item in refs)
    reset = events["alert_appeared"] or events["form_rebuilt"] or snapshot.get("form_rebuilt")
    if invalid or reset:
        for fact in memory["verified_facts"].values():
            if isinstance(fact, dict) and fact.get("durability") == "ephemeral":
                fact["status"] = "needs_reverify"
        if not memory.get("_form_dirty") or reset:
            memory["_refill_start"] = len(log)
        memory["_form_dirty"] = True

    if not memory.get("_form_dirty"):
        return
    fields = {
        r["fingerprint"] for r in refs
        if r.get("role") in {"textbox", "combobox", "checkbox"}
        and r.get("autocomplete") != "one-time-code" and r.get("fingerprint")
    }
    filled = {
        a["fingerprint"] for a in log[memory.get("_refill_start", len(log)):]
        if a.get("ok") and a.get("fingerprint")
        and a.get("action_type") in {"fill_ref", "select_ref", "check_ref"}
    }
    ready = any(re.search(r"đã điền lại đầy đủ", status, re.I) for status in snapshot.get("statuses") or [])
    if (ready and not invalid and not reset) or (len(fields) >= 3 and fields <= filled):
        memory["_form_dirty"] = False
        memory.pop("_refill_start", None)


def update_memory(
    snapshot: Snapshot,
    memory: dict[str, Any],
    ctx: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Cập nhật dữ kiện xuyên phòng và trạng thái biểu mẫu từ ảnh chụp hiện tại."""
    ensure_memory_structure(memory)
    text = str(snapshot.get("text") or "")
    step = int((ctx or {}).get("step_index") or 0)
    _read_wallet(text, memory, step)
    drawer = re.search(r"Ngăn kệ số\s*:\s*(\d)\b", text, re.I)
    if drawer:
        _put_verified(memory, "drawer_digit", drawer[1], durability="durable",
                      channel="dom_text", step=step, exact_text=drawer[0])
    _update_stamp(snapshot, memory, step)
    _update_form(snapshot, memory, _read_page_events(memory, ctx))
    return memory
