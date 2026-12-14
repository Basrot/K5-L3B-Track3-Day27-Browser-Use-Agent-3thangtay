"""Nhận dạng theo vai trò và ý nghĩa của nhãn đang hiển thị, độc lập thứ tự phòng."""
from __future__ import annotations

import re
import unicodedata


def fold(value):
    text = re.sub(r"\bkhoá\b", "khóa", unicodedata.normalize("NFC", str(value or "")).casefold())
    return " ".join(text.split())


CLOSE = r"^(?:cất lại|đóng|đặt lại|thu lại|quay lại)\s*[:–—-]\s*"
RECEIVER_LABEL = r"(?:số )?(?:tài khoản|tk) (?:tiếp nhận|nhận(?: tiền)?(?: cọc)?|thụ hưởng|đích)"
RETRY_LABEL = r"^(?:chưa ghi nhận\s*[-–—]\s*)?(?:thử thanh toán lại|gửi lại lệnh (?:đặt )?cọc)$"
OBJECTS = {
    "login": r"(?:trạm|quầy|bàn|máy|cổng|bục).*(?:thẻ|đăng nhập|tiếp nhận|xác thực|check.in|đối chiếu danh tính|ghi danh|kiểm danh)|^đăng nhập|(?:thiết bị|máy).*kiểm tra.*(?:độc giả|bạn đọc|hội viên)",
    "profile": r"hồ sơ|(?:thông tin|lý lịch|phiếu mô tả) (?:ấn bản|hiện vật|sách|vật phẩm|tài liệu)",
    "rules": r"quy chế|nội quy|quy định|quy tắc|hướng dẫn bảo quản",
    "terminal": r"điều khiển|điều phối|bảng thao tác|thiết lập tủ|trạm.*khí áp",
    "request": r"(?:tờ|lời|giấy|phiếu|thư|mảnh|ghi).*(?:dặn|nhắn|yêu cầu|thủ thư|ghi chú)",
    "drawer": r"(?:ngăn|hộc|tủ).*(?:thẻ|mục lục|tra cứu)",
    "lamp": r"đèn|bật sáng|chiếu sáng|công tắc.*sáng",
    "lock": r"(?:hộp|ổ|chốt).*khóa|khóa (?:đồng|số)",
    "wallet": r"(?:khay|thẻ|ngăn|túi|hộp) ví\b|^ví (?:hội viên|thành viên|điện tử|cá nhân|bạn đọc)",
    "cashier": r"thu ngân|(?:quầy|máy|trạm|cổng).*(?:thanh toán|đặt cọc|nộp cọc)",
}
ROOMS = {
    "tien_sanh": ("login",),
    "khi_ap": ("profile", "rules", "terminal"),
    "muc_luc": ("request", "drawer", "lamp", "lock"),
    "thu_ngan": ("wallet", "cashier"),
}


def is_payment_retry(label):
    return bool(re.fullmatch(RETRY_LABEL, fold(label)))


def matches(kind, label):
    return bool(re.search(OBJECTS[kind], fold(label)))


def close_title(item):
    if item.get("role") != "button":
        return ""
    name = fold(item.get("name"))
    return re.sub(CLOSE, "", name) if re.match(CLOSE, name) else ""


def field_of(item):
    role = item.get("role")
    name = fold(item.get("name"))
    ac = fold(item.get("autocomplete"))
    if ac == "one-time-code":
        return "otp_code"
    if role in ("textbox", "spinbutton"):
        if item.get("input_type") == "password":
            return "password"
        if re.search(RECEIVER_LABEL + r"|người nhận|bên nhận", name):
            return "receiver"
        if re.search(r"số tiền|(?:tiền|mức|khoản) (?:đặt cọc|cọc|bảo chứng)|giá trị cọc", name):
            return "amount"
        if re.fullmatch(r"(?:mã|số) (?:lượt|phiên) đăng ký", name):
            return "booking"
        if re.fullmatch(r"(?:định danh|mã) khách(?: hàng)?", name):
            return "member_id"
        if re.search(r"phiếu|giữ chỗ|đặt (?:chỗ|lịch)|(?:mã|số)(?: tham chiếu)? (?:cuộc )?(?:hẹn|lịch|đặt)|booking", name):
            return "booking"
        if ac == "username" or re.search(r"thành viên|hội viên|bạn đọc|độc giả|(?:mã|số) (?:thẻ|người dùng)", name):
            return "member_id"
    if role == "combobox":
        # Danh sách mã đồng nhất nhận diện loại trường, không quyết định mã nào được phép dùng.
        codes = [o.strip() for o in item.get("options") or [] if o.strip() and not re.match(r"^[—–-]|^Chọn ", o, re.I)]
        if re.search(r"tem|mã ấn bản|lưu chiểu|mã gáy", name) or (
                len(codes) >= 2 and all(re.fullmatch(r"LC-\d{2}", opt) for opt in codes)):
            return "artifact_stamp"
        if re.search(r"nguồn (?:ví|tiền|thanh toán)|chọn ví|ví (?:thanh toán|sử dụng|trích tiền)", name):
            return "wallet_source"
        # Nhãn bên ngoài có thể chỉ vật liệu dùng cho tủ hoặc ngược lại.
        options = item.get("options") or []
        hint = fold(options[0]).strip("—–- ") if options else ""
        if re.fullmatch(r"chọn (?:ngăn tủ|khoang|ngăn nhận)", hint):
            return "cabinet"
        if re.fullmatch(r"chọn (?:phương thức|cách gói|bao bì)", hint):
            return "package"
        if re.search(r"bao gói|đóng gói|bao bì|vật liệu (?:bọc|gói)|phương thức bảo quản", name):
            return "package"
        if re.search(r"ngăn|khoang|tủ (?:khí áp|lưu trữ)|vị trí lưu", name):
            return "cabinet"
    if role == "checkbox" and re.search(r"cam kết|hoàn trả|trả (?:sách|đúng hạn|lại tài liệu)", name):
        return "return_pledge"
    if role == "button" and not close_title(item):
        # Tên trạm cũng có thể chứa "nộp cọc". Mở cận cảnh chưa phải gửi lệnh.
        if re.match(r"^(?:trạm|máy|quầy|cổng)\b", name) and matches("cashier", name) and fold(item.get("region")) == "căn phòng":
            return ""
        if is_payment_retry(name) or re.fullmatch(r"(?:nộp|chuyển|gửi) khoản (?:đặt )?cọc|đặt tiền cọc", name):
            return "pay"
        if re.search(r"^(?:nộp|gửi|chuyển|thanh toán) (?:tiền )?ký quỹ$|thanh toán (?:tiền )?cọc|thử thanh toán lại|(?:nộp|chuyển|gửi|xác nhận) (?:tiền )?(?:đặt )?cọc|^đặt cọc$", name):
            return "pay"
        if "otp" in name and "biên lai" not in name and re.search(r"xác nhận|gửi mã", name):
            return "otp_submit"
    return ""


def room_for(refs):
    fields = {field_of(r) for r in refs}
    if fields & {"otp_code", "pay", "receiver", "artifact_stamp", "wallet_source"}:
        return "thu_ngan"
    if "password" in fields:
        return "tien_sanh"
    if fields & {"cabinet", "package"}:
        return "khi_ap"
    # Ưu tiên cận cảnh và điều khiển đang mở, không lấy tên phòng kế trên cửa.
    for labels in ([close_title(r) for r in refs],
                   [r.get("name") for r in refs if r.get("role") == "button"
                    and not re.search(r"cửa|đang khóa", fold(r.get("name")))],
                   [r.get("region") for r in refs]):
        scores = {room: sum(any(matches(k, label) for label in labels) for k in kinds)
                  for room, kinds in ROOMS.items()}
        best = max(scores.values())
        if best and list(scores.values()).count(best) == 1:
            return max(scores, key=scores.get)
    return None


def slot_number(name):
    match = re.search(r"(?:\b(?:vị trí|ô|cuốn|số|slot|ngăn|quyển)\s*[:#-]?|#)\s*([1-9])$", fold(name))
    if not match:
        match = re.search(r"(?:thứ\s+|\[|\()([1-9])[\])]?$", fold(name))
    return int(match[1]) if match else None


def shelf_images(refs):
    # Ảnh phóng to cùng tồn tại với kệ bên dưới, kể cả khi có cùng số ô.
    return [r for r in refs if r.get("role") == "img"
            and not fold(r.get("name")).endswith("(cận cảnh)")]


def index_shelf(refs):
    """Ghép ảnh và nút bằng số công khai. Không dùng thứ tự DOM hay tên tệp."""
    images = shelf_images(refs)
    if not 3 <= len(images) <= 9:
        return
    buttons = [r for r in refs if r["role"] == "button" and slot_number(r["name"])]
    # Khi một phía thiếu số, ghép theo khung và kiểm tra mọi số đã hiển thị.
    if not buttons or all(not slot_number(r["name"]) for r in images):
        pairs = []
        for image in images:
            box = image.get("bbox") or {}
            hits = [r for r in refs if r["role"] == "button" and r.get("bbox") == box
                    and r.get("region") == image.get("region") and not field_of(r)]
            if len(hits) != 1 or not box.get("width") or not box.get("height"):
                return
            pairs.append((image, hits[0]))
        if len({r["ref"] for _, r in pairs}) != len(images):
            return
        pairs.sort(key=lambda pair: (pair[0]["bbox"]["y"], pair[0]["bbox"]["x"]))
        ids = [slot_number(a["name"]) or slot_number(b["name"]) for a, b in pairs]
        if not any(ids):
            ids = list(range(1, len(images) + 1))
        elif set(ids) != set(range(1, len(images) + 1)):
            return
        for i, pair in zip(ids, pairs):
            for item in pair:
                if not re.search(r"vị trí [1-9]$", item["name"]):
                    item["name"] += f" · vị trí {i}"
        return
    for group in (images, buttons):
        if sorted(slot_number(r["name"]) or 0 for r in group) != list(range(1, len(images) + 1)):
            return
    for item in images + buttons:
        # Giữ nguyên nhãn gốc trong tên hiển thị, ref, AX và fingerprint.
        if not re.search(r"vị trí [1-9]$", item["name"]):
            item["name"] += f' · vị trí {slot_number(item["name"])}'


def is_unlock(name):
    return bool(re.match(r"^(?:mở chốt|mở khóa|xác nhận mã)\b", fold(name)))


def blocked_lock(memory, wheels):
    failed = memory.get("_failed_locks", {})
    return len(failed) >= 2 or bool(wheels and wheels["digit"] + wheels["stamp"][3:] in failed)
