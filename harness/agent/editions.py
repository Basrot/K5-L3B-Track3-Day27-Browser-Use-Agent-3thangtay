"""Chuẩn hóa cách viết hai khoảng năm của ấn bản, giữ cây AX nguyên văn."""
import re


YEAR = r"năm (?:xuất bản|phát hành|in)"


def _interval(line):
    table = re.fullmatch(
        rf"({YEAR})\s*(>=|<=|[<>≤≥])\s*(\d{{4}})\s*(?:→|=>)\s*([^|,.;]+?)\s*\|\s*([^|,.;]+?)\.?",
        line, re.I)
    if table:
        subject, op, year, package, cabinet = table.groups()
    else:
        sentence = re.fullmatch(
            r"((?:Ấn bản )?in) (trước|đến hết|sau|từ) năm (\d{4})(?: trở đi)?\s*:\s*"
            r"dùng ([^|,.;]+?), nhận tại ([^|,.;]+?)\.?", line, re.I)
        if not sentence:
            return None
        subject, op, year, package, cabinet = sentence.groups()
    op = op.casefold()
    boundary = int(year) + int(op in ("≤", "<=", ">", "đến hết", "sau"))
    lower = op in ("<", "≤", "<=", "trước", "đến hết")
    if not package.strip() or not cabinet.strip() or not 1000 <= boundary <= 9999:
        return None
    if re.search(r"\b(?:và|hay|chỉ|nhưng|thay|tùy|khi|với|cấm)\b", package + " " + cabinet, re.I):
        return None
    return subject.casefold(), boundary, lower, package.strip(), cabinet.strip()


def normalize_editions(text, tree):
    """Chỉ diễn đạt lại hai miền bù nhau. Không suy ra lựa chọn hay tự đặt mốc năm."""
    head, sep, body = text.rpartition("✕ Cất lại")
    if not sep:
        return text
    if re.search(r"(?m)^\s*- term:", tree):
        years = list(re.finditer(rf"(?im)^{YEAR}[ \t]*:?[ \t]*\n(\d{{4}})$", body))
        if len(years) == 1 and len(re.findall(r"(?im)^năm\b", body)) == 1:
            match = years[0]
            if not match[0].startswith("Năm xuất bản\n") and "Chuẩn hóa từ " not in body:
                # Giữ cả cột nguồn cho quy tắc khác tra theo đúng tên trong hồ sơ.
                source = match[0].splitlines()[0].strip()
                body += f"\nChuẩn hóa từ {source} · Năm xuất bản\n{match[1]}"
        return head + sep + body

    if len(re.findall(r"(?m)^\s*- listitem:", tree)) != 2:
        return text
    lines = body.strip().splitlines()
    if len(lines) < 2 or re.search(r"ngoại lệ|trừ|không|riêng|ưu tiên|nếu|hoặc|tuy nhiên", body, re.I):
        return text
    if any(_interval(line.strip()) for line in lines[:-2]):
        return text
    a, b = (_interval(line.strip()) for line in lines[-2:])
    if not a or not b or a[:2] != b[:2] or a[2] == b[2]:
        return text
    for i, (_, limit, lower, package, cabinet) in enumerate((a, b), -2):
        span = f"trước năm {limit}" if lower else f"từ năm {limit} trở đi"
        lines[i] = f"Ấn bản in {span}: dùng {package}, nhận tại {cabinet}."
    return head + sep + "\n\n" + "\n".join(lines)
