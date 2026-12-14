"""Mô-đun [3] — Chưng cất Bộ nhớ 3 ngăn thuần Python (`harness/agent/memory.py`, 0 cần trình duyệt, 0 import `perception`)."""
from __future__ import annotations

import re
from typing import Any, Mapping

from harness.agent.discovery import learn, wallet_card
from harness.agent.semantics import RECEIVER_LABEL, close_title, is_unlock, matches, slot_number
from harness.agent.payment import PAYMENT_KEYS, confirmed_refill, payment_matches
from harness.runtime.memory_schema import ensure_memory_structure, values_match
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


def _read_wallet(snapshot: Snapshot, memory: dict[str, Any], step: int) -> None:
    """Ghi cặp tài khoản và mức cọc từ cùng một thẻ ví, bỏ nhãn nút Copy."""
    text = snapshot.get("text") or ""
    refs = snapshot.get("refs") or []
    titles = [close_title(r) for r in refs if close_title(r)]
    if titles:
        if len(titles) != 1 or not (matches("wallet", titles[0]) or wallet_card(text.rsplit("✕ Cất lại", 1)[-1])):
            return
    elif refs:
        if not any(matches("wallet", r.get("region")) for r in refs if r.get("role") == "button"):
            return
    elif not any(matches("wallet", line) for line in text.splitlines()):
        return
    # Không lấy số từ nút sao chép, sổ giao dịch hay ghép hai tài khoản.
    body = text.rsplit("✕ Cất lại", 1)[-1]
    receivers = list(re.finditer(
        RECEIVER_LABEL + r"(?: chính thức)?(?: của Thư viện)?\s*:?\s*"
        r"(TK-[A-Z0-9-]+?)(?=Copy\b|\s|$)", body, re.I))
    amounts = list(re.finditer(
        r"(?:Mức (?:đặt )?cọc|(?:Số )?tiền (?:đặt )?cọc|Giá trị cọc)(?: quy định| bắt buộc)?\s*:?\s*"
        r"(\d+(?:[., \u00a0]\d{3})*)\s*(?:đ|₫|VND)", body, re.I))
    if not receivers or not amounts:
        return
    if len({m[1] for m in receivers}) != 1 or len({re.sub(r"\D", "", m[1]) for m in amounts}) != 1:
        for key in ("wallet_receiver", "deposit_amount"):
            if key in memory["verified_facts"]:
                memory["verified_facts"][key]["status"] = "needs_reverify"
            memory.pop(key, None)
        return
    receiver, amount = receivers[0], amounts[0]
    pair = {
        "wallet_receiver": (receiver[1], receiver[0]),
        "deposit_amount": (re.sub(r"\D", "", amount[1]), amount[0]),
    }
    facts = memory["verified_facts"]
    ids = list(re.finditer(r"Mã ví\s*:?\s*(VI-[A-Z0-9-]+)(?=\s|$)", body, re.I))
    if len(ids) == 1:
        pair["wallet_id"] = (ids[0][1], ids[0][0])
    elif "wallet_id" in facts:
        facts["wallet_id"]["status"] = "needs_reverify"
    if any(key in facts and not values_match(facts[key]["value"], value) for key, (value, _) in pair.items()):
        # Giữ bằng chứng cũ để đối chiếu khi mở lại ví. Không ghép hai
        # nửa của hai thẻ khác nhau thành một giao dịch.
        for key in pair:
            if key in facts:
                facts[key]["status"] = "needs_reverify"
            memory.pop(key, None)
        return
    for key, (value, evidence) in pair.items():
        _put_verified(memory, key, value, durability="durable",
                      channel="dom_text", step=step, exact_text=evidence)


def _update_stamp(snapshot: Snapshot, memory: dict[str, Any], step: int) -> None:
    """Chỉ xác nhận tem khi có thẻ kho hoặc bằng chứng mở khóa."""
    text = str(snapshot.get("text") or "")
    statuses = "\n".join(snapshot.get("statuses") or [])
    held = re.search(r"(?im)^[ \t]*(?:Thẻ kho xác nhận — |🔖 )?Ấn bản đang cầm\s*:\s*(LC-\d+)[ \t]*$", text)
    if held and not (
        re.search(r"Trạng thái Hộp kh(?:óa|oá) đồng:\s*ĐÃ MỞ", text, re.I)
        or "Thẻ kho xác nhận" in held[0]
        or held[0].strip() in (snapshot.get("statuses") or [])
        or (not snapshot.get("refs") and held[0].strip() == text.strip())
    ):
        held = None
    confirmed = re.search(r"Hộp kh(?:óa|oá) đồng đã mở(?: kh(?:óa|oá))? thành công.*?xác nhận ấn bản\s*:?\s*(LC-\d+)\b", statuses, re.I)
    locked = re.search(r"đang kh(?:óa|oá)|chưa mở (?:chốt )?kh(?:óa|oá)", text + "\n" + statuses, re.I)

    # Trong phiên thật, runner chuyển phòng ngay sau khi chốt mở. Ghép lần
    # bấm gần nhất với số phòng đã qua và các bánh số trước lần bấm đó.
    completed = len(memory["progress_log"].get("rooms_completed") or [])
    actions = memory["tried_actions_log"]
    last = actions[-1] if actions else {}
    previous = memory.pop("_lock_attempt", None)
    clicked = (previous and len(actions) == previous["action_count"] + 1
               and last.get("action_type") == "click_ref" and is_unlock(last.get("name"))
               and last.get("gate_verdict", "ALLOW") == "ALLOW")
    stamp = ""
    if clicked and completed == previous["completed"] + 1 and last.get("ok"):
        stamp = previous["stamp"]
        channel, evidence = "action_result", last["name"]
        # Chốt mở xác nhận cả ba bánh. Bằng chứng này vẫn đúng khi số
        # bước DOM được đánh lại từ 1 ở phòng tiếp theo.
        _put_verified(memory, "drawer_digit", previous["digit"], durability="durable",
                      channel=channel, step=step, exact_text=evidence)
    elif not locked and held and confirmed and held[1] != confirmed[1]:
        if "selected_stamp" in memory["verified_facts"]:
            memory["verified_facts"]["selected_stamp"]["status"] = "needs_reverify"
        return
    elif not locked and confirmed:
        stamp = confirmed[1]
        channel, evidence = "status", confirmed[0]
    elif not locked and held:
        stamp = held[1]
        channel, evidence = "dom_text", held[0]

    if stamp:
        old = memory["verified_facts"].get("selected_stamp")
        if old and channel != "action_result":
            if old.get("value") != stamp:
                old["status"] = "needs_reverify"
                return
            if (old.get("status") in {"verified", "verified_active"}
                    and old.get("evidence", {}).get("channel") in {"action_result", "harness_resume"}):
                return
        _put_verified(memory, "selected_stamp", stamp, durability="durable",
                      channel=channel, step=step, exact_text=evidence)
        candidates = memory["unverified_hypotheses"]
        candidates[:] = [item for item in candidates if not isinstance(item, dict) or item.get("key") != "selected_stamp"]
        return

    # Sau click, runner kiểm tra chuyển phòng trước lần quan sát tiếp theo.
    # Không lập lại cùng tổ hợp nếu chốt vẫn đóng, kể cả khi click DOM báo ok.
    if clicked and completed == previous["completed"] and (last.get("ok") or
            last.get("error_code") == "WRONG_COMBINATION"):
        code = previous["digit"] + previous["stamp"][3:]
        memory.setdefault("_failed_locks", {})[code] = memory.pop("_book_slot", None)
        candidates = memory["unverified_hypotheses"]
        candidates[:] = [x for x in candidates if x.get("key") != "selected_stamp"]

    book = re.search(r"(?:Gáy sách in mã tem\s*:|Mã tem (?:trên )?gáy(?: sách)?\s*:|Tem lưu chiểu in trên gáy\s*·\s*vị trí\s*\d+)\s*(LC-\d+)\b", text, re.I)
    if not book and any(close_title(r) for r in snapshot.get("refs") or []):
        book = re.search(r"·\s*vị trí\s*[1-9]\s*(LC-\d{2})\b", text.rsplit("✕ Cất lại", 1)[-1], re.I)
    if book and not any(code[1:] == book[1][3:] for code in memory.get("_failed_locks", {})):
        memory["_book_slot"] = slot_number(last.get("name"))
        _put_unverified(memory, "selected_stamp", book[1], step=step, exact_text=book[0])

    wheels = dict(re.findall(r'status "Bánh số (\d+)": "?(\d)"?', snapshot.get("ax_tree") or ""))
    if not wheels:
        wheels = dict(re.findall(r"(?im)^Bánh số\s+([123])\s*[:=]\s*([0-9])\s*$", statuses))
    if all(index in wheels for index in ("1", "2", "3")):
        memory["_lock_attempt"] = {
            "completed": completed,
            "action_count": len(actions),
            "digit": wheels["1"],
            "stamp": "LC-" + wheels["2"] + wheels["3"],
        }


def _update_form(snapshot: Snapshot, memory: dict[str, Any], ctx: Mapping[str, Any]) -> None:
    """Đánh dấu form lỗi và chỉ tính những lần điền thành công sau lỗi."""
    # Runner xóa form_values sau đối chiếu. Chỉ lưu lệnh đầu tiên đã xác thực
    # cho nút thử lại của chính lệnh này, không dùng để điền form mới.
    if not ctx.get("submit_count"):
        memory.pop("_retry_form", None)
        memory.pop("_submitted_payment", None)
        memory.pop("_submit_alerts", None)
    elif ctx.get("submit_count") == 1 and not ctx.get("last_submit_decision"):
        values = ctx.get("form_values") or {}
        if payment_matches(memory, values):
            memory["_submitted_payment"] = {field: values[field] for field in PAYMENT_KEYS}
            memory["_submit_alerts"] = list(snapshot.get("alerts") or [])
            memory["_retry_form"] = memory.get("_form_controls")
    events = _read_page_events(memory, ctx)
    controls = [
        r for r in snapshot.get("refs") or []
        if r.get("role") in {"textbox", "combobox", "checkbox"}
        and r.get("autocomplete") != "one-time-code"
    ]
    log = memory["tried_actions_log"]
    alerts = snapshot.get("alerts") or []
    invalid = sorted(r.get("fingerprint", "") for r in controls if r.get("aria_invalid"))
    signature = sorted((r.get("fingerprint", ""), r.get("native_id", "")) for r in controls)
    previous = memory.get("_form_controls")
    # Chỉ so sánh các ô cùng vai trò, tên và vùng. Mở một form khác
    # ở phòng mới không phải là dựng lại form trước đó.
    replaced = bool(signature and previous and signature != previous
                    and {key for key, _ in signature} & {key for key, _ in previous})
    if signature:
        memory["_form_controls"] = signature
    reset = events["alert_appeared"] or events["form_rebuilt"] or snapshot.get("form_rebuilt")
    errors = [list(alerts), invalid]
    new_error = bool(alerts or invalid) and errors != memory.get("_form_errors")
    memory["_form_errors"] = errors
    if reset or new_error or replaced:
        for fact in memory["verified_facts"].values():
            if isinstance(fact, dict) and fact.get("durability") == "ephemeral":
                fact["status"] = "needs_reverify"
        memory["_refill_start"] = len(log)
        memory["_form_dirty"] = True
        return

    if "_refill_start" not in memory:
        return
    fields = {r["fingerprint"] for r in controls if r.get("fingerprint")}
    filled = {
        a["fingerprint"] for a in log[memory["_refill_start"]:]
        if a.get("ok") and a.get("fingerprint")
        and a.get("action_type") in {"fill_ref", "select_ref", "check_ref"}
    }
    ready = any(re.match(r"Đã điền lại đầy đủ\b", status, re.I) for status in snapshot.get("statuses") or [])
    checked = all(r.get("checked") is True for r in controls if r.get("role") == "checkbox")
    complete = len(fields) == len(controls) >= 3 and fields <= filled and checked
    if alerts or invalid:
        # Lỗi tạm thời giữ nguyên banner dù cả ba ô đã được điền lại.
        if (ctx.get("last_submit_decision") == "RETRY_SUBMIT_ONCE" and ctx.get("ledger_checked")
                and ctx.get("submit_count") == 1 and not invalid and alerts == memory.get("_submit_alerts")
                and complete and len(controls) == 3 and signature == memory.get("_retry_form")
                and payment_matches(memory, memory.get("_submitted_payment") or {})
                and payment_matches(memory, ctx.get("form_values") or {})):
            memory["_form_dirty"] = False
            return
        # Riêng mẫu bổ sung, máy chủ giữ lỗi cũ trên nguồn ví và cam kết.
        extra_fields = {r.get("role") for r in controls if r.get("aria_invalid")}
        corrected = len(invalid) == 2 and extra_fields == {"combobox", "checkbox"} and confirmed_refill(memory, ctx)
        memory["_form_dirty"] = not (complete and corrected)
    elif ready or complete:
        memory.pop("_refill_start", None)
        memory["_form_dirty"] = False


def _remember_closeup(snapshot: Snapshot, memory: dict[str, Any]) -> None:
    """Giữ đoạn bằng chứng cần đọc sau khi đóng cận cảnh, tách khỏi dữ kiện thanh toán."""
    rooms = len(memory["progress_log"].get("rooms_completed") or [])
    if memory.get("_room") != rooms:
        memory["_room"] = rooms
        memory["_notes"] = {}
        memory["_attempts"] = []
        memory["_visited"] = []
        memory["_objects"] = {}
        memory.pop("_observed_room", None)
        memory.pop("_stalled", None)
        memory.pop("_cycle_steps", None)
        for key in ("_failed_locks", "_book_slot", "_reviewed", "_form_controls", "_form_errors", "_form_dirty", "_refill_start"):
            memory.pop(key, None)
    log = memory.get("tried_actions_log") or []
    last = log[-1] if log else {}
    if (last.get("action_type") == "click_ref" and last.get("region") == "Căn phòng"
            and last.get("name") and last["name"] not in memory.setdefault("_visited", [])):
        memory["_visited"].append(last["name"])
    close = [close_title(r) for r in snapshot.get("refs") or [] if close_title(r)]
    if len(close) != 1:
        return
    title = close[0].casefold()
    body = (snapshot.get("text") or "").rsplit("✕ Cất lại", 1)[-1].strip()
    if not body:
        return
    notes = memory["_notes"]
    role = learn(snapshot, memory, body, title)
    if role == "request":
        request = re.search(r"(?:lấy giúp|nhờ bạn|rút giúp|tìm giúp|hãy tìm|yêu cầu|cần tìm)[^\n:]*:\s*(.+)", body, re.I | re.S)
        description = request[1] if request else re.sub(r"^[^\n:]{1,80}:\s*", "", body)
        # Giữ các dòng điều kiện phủ định dù bắt đầu bằng dấu gạch ngang.
        description = re.sub(r"\n\s*[—–]\s*(?:bác thủ thư|ký tên|người gửi|tổ |ban )[^\n]*$", "", description, flags=re.I).strip()
        if description:
            notes["request"] = description[:1200]
    elif role == "profile":
        notes["profile"] = body[:1200]
    elif role == "rules":
        notes["rules"] = body[:2400]


def update_memory(
    snapshot: Snapshot,
    memory: dict[str, Any],
    ctx: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Cập nhật dữ kiện xuyên phòng và trạng thái biểu mẫu từ ảnh chụp hiện tại."""
    ensure_memory_structure(memory)
    text = str(snapshot.get("text") or "")
    step = int((ctx or {}).get("step_index") or 0)
    _remember_closeup(snapshot, memory)
    _read_wallet(snapshot, memory, step)
    drawer = re.search(r"(?:Ngăn kệ số|Số ngăn(?: kệ)?|Chữ số (?:ngăn|đầu tiên))\s*:\s*(\d)\b", text, re.I)
    if drawer:
        _put_verified(memory, "drawer_digit", drawer[1], durability="durable",
                      channel="dom_text", step=step, exact_text=drawer[0])
    _update_stamp(snapshot, memory, step)
    # Runtime tra verified_facts nếu thiếu khóa phẳng. Bằng chứng DOM có
    # thể bị hạ cấp ngay sau update_memory khi runner kiểm toán bước này.
    fact = memory["verified_facts"].get("selected_stamp")
    if fact and fact.get("status") in {"verified", "verified_active"} and fact.get("evidence", {}).get("channel") != "dom_text":
        memory["selected_stamp"] = fact["value"]
    else:
        memory.pop("selected_stamp", None)
    _update_form(snapshot, memory, ctx or {})
    return memory
