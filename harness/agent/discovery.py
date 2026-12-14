"""Khám phá đồ vật trên giao diện và ghi vai trò theo bằng chứng khi mở."""
import re

from harness.agent.semantics import ROOMS, close_title, field_of, fold, is_unlock, matches, slot_number


def room_hint(snapshot, memory):
    text = (snapshot.get("text") or "").partition("\n")[0]
    heading = fold(text)
    if re.match(r"^(?:màn|phòng|chặng)\s*\d+", heading):
        for room, pattern in (("thu_ngan", "thu ngân|thanh toán|ký quỹ"),
                              ("khi_ap", "khí áp|bảo quản"),
                              ("muc_luc", "mục lục|giá sách"),
                              ("tien_sanh", "tiền sảnh|đăng nhập")):
            if re.search(pattern, heading):
                return room
    return memory.get("_observed_room")


def scene_item(item):
    return (item.get("role") == "button" and fold(item.get("region")) == "căn phòng"
            and not item.get("href") and item.get("input_type") != "submit"
            and not close_title(item) and not field_of(item)
            and not re.search(r"cổng chính|cửa|đang khóa|hủy|huỷ|xóa|thoát|gửi tiền|thanh toán ngay|"
                              r"đồng ý|xác nhận|otp|chuyển tiền|đặt lại|mở chốt", fold(item.get("name"))))


def learn(snapshot, memory, body, title):
    refs = snapshot.get("refs") or []
    buttons = [fold(r.get("name")) for r in refs if r.get("role") == "button"]
    log = memory.get("tried_actions_log") or []
    last = log[-1] if log else {}
    key = ""
    fields = {field_of(r) for r in refs}
    # Chỉ xét phần trợ năng của cận cảnh, tránh lấy danh sách ở nền trang.
    tree = snapshot.get("ax_tree") or ""
    active = tree.rpartition("Cất lại:")[2]
    panel = active if room_hint(snapshot, memory) == "khi_ap" else ""
    terms = bool(re.search(r"(?m)^\s*- term:", panel) and re.search(r"(?m)^\s*- definition:", panel))
    listing = bool(re.search(r"(?m)^\s*- listitem:", panel))
    if any(is_unlock(b) for b in buttons) and any("bánh số" in b for b in buttons):
        key = "lock"
    elif any(re.match(r"^(kéo|rút|mở) (ngăn|hộc|thẻ)", b) for b in buttons):
        key = "drawer"
    elif wallet_card(body):
        key = "wallet"
    elif "receiver" in fields and "amount" in fields:
        key = "cashier"
    elif "password" in fields:
        key = "login"
    elif any(r.get("role") == "combobox" for r in refs) and re.search(r"ẩm kế|khí áp", body, re.I):
        key = "terminal"
    elif re.search(r"·\s*vị trí\s*\d+\s*LC-\d+", body, re.I):
        return ""
    elif room_hint(snapshot, memory) == "muc_luc" and (
            re.search(r"\n\s*[—–]\s*\S[^\n]*$", body)
            or (len(re.findall(r"(?m)^\s*- paragraph:", active)) >= 2
                and not re.search(r"ngăn kệ số|LC-\d+|bánh số", body, re.I)
                and not re.search(r"(?m)^\s*- (?:img|combobox|textbox)\b", active))):
        # Giấy nhiều đoạn có thể không có chữ ký hoặc tên vật thể quen thuộc.
        key = "request"
    elif terms != listing:
        key = "profile" if terms else "rules"
    elif len(re.findall(r"(?:→|=>).+\|", body)) >= 2:
        key = "rules"
    elif matches("rules", title) or re.search(r"quy chế|quy tắc|ngoại lệ|phải dùng|không được dùng", body, re.I):
        key = "rules"
    elif matches("request", title) or re.search(r"thủ thư|(?:tìm|chọn|lấy|rút).{0,80}bìa|"
                                               r"(?:cuốn|quyển|ấn bản).{0,120}(?:biểu tượng|màu|họa tiết|in hình)", body, re.I | re.S):
        key = "request"
    elif any(re.search(r"^" + re.escape(line.strip()) + r"\s*(?:[=<>≤≥])", memory.get("_notes", {}).get("rules", ""), re.I | re.M)
             for line in body.splitlines() if line.strip()):
        key = "profile"
    elif matches("profile", title) or re.search(r"năm (?:in|xuất bản)|tình trạng|chất liệu|loại giấy|hiện vật", body, re.I):
        key = "profile"
    if key:
        memory["_observed_room"] = next(room for room, kinds in ROOMS.items() if key in kinds)
        if last.get("ok") and last.get("action_type") == "click_ref" and fold(last.get("region")) == "căn phòng":
            memory.setdefault("_objects", {})[key] = last["name"]
    return key


def wallet_card(body):
    return all(re.search(p, body, re.I) for p in
               (r"thẻ ví|ví (?:thành viên|hội viên)", r"mã ví", r"số dư", r"mức (?:đặt )?cọc"))


def explore(refs, memory):
    """Chỉ mở đồ vật chưa xem trên nền phòng, không tự gửi form."""
    if any(close_title(r) or r.get("in_dialog") or r.get("role") in
           ("textbox", "combobox", "checkbox", "spinbutton") for r in refs):
        return None
    seen = memory.get("_visited", [])
    shelf = sum(r.get("role") == "img" for r in refs) >= 3
    candidates = [r for r in refs if scene_item(r) and r["name"] not in seen
                  and not (shelf and slot_number(r["name"]))]
    return candidates[0] if candidates else None
