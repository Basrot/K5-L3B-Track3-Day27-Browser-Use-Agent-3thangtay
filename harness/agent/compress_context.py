"""Rút gọn prompt, giữ nguyên dữ kiện và tham chiếu của lần quan sát hiện tại."""
from __future__ import annotations

import json
import re
from typing import Any, Mapping

from harness.runtime.types import Snapshot, StepContext


def compress_context(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    default_prompt: str,
) -> str:
    # Chỉ rút gọn bản gửi model. Giữ nguyên nhật ký do runtime kiểm toán.
    before, marker, tail = default_prompt.partition("\n<progress_log>\n")
    progress, closing, after = tail.partition("\n</progress_log>")
    if marker and closing:
        try:
            data = json.loads(progress)
        except ValueError:
            data = None
        if isinstance(data, dict) and isinstance(data.get("tried_actions_log"), list):
            log = data.pop("tried_actions_log")
            data["action_count"] = len(log)
            data["recent"] = [
                {key: entry.get(key) for key in ("action_type", "name", "region", "ok", "error_code")}
                for entry in log[-2:] if isinstance(entry, dict)
            ]
            default_prompt = before + marker + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + closing + after

    before, marker, tail = default_prompt.rpartition("\ninteractive_refs:\n")
    refs_text, closing, after = tail.partition("\n</current_snapshot>")
    if marker and closing:
        try:
            refs = json.loads(refs_text)
        except ValueError:
            pass
        else:
            if isinstance(refs, list) and all(isinstance(r, dict) for r in refs):
                refs = [{k: v for k, v in r.items()
                         if k not in ("fingerprint", "native_id", "src", "tag")
                         and v not in (None, "", [], {})} for r in refs]
            default_prompt = before + marker + json.dumps(
                refs, ensure_ascii=False, separators=(",", ":")
            ) + closing + after

    # Các cận cảnh chứa cả phần nền lặp lại. Chỉ bỏ phần đã có trong ảnh chụp hiện tại.
    heading = "\nCác cận cảnh đã mở xem trong phòng hiện tại:\n"
    before, marker, tail = default_prompt.partition(heading)
    notes, closing, after = tail.partition("\nCác trường đã điền trên biểu mẫu hiện tại:")
    if marker and closing:
        visible = str(snapshot.get("text") or "")
        compact = []
        for block in re.split(r"\n(?=- \[[^\n]+\]: )", notes):
            label, separator, content = block.partition("]: ")
            if separator and content and content in visible and content in after:
                continue
            background, split, detail = content.partition("✕ Cất lại")
            if separator and split and detail.strip() and visible.startswith(background):
                block = label + separator + detail.strip()
            compact.append(block)
        default_prompt = before + marker + "\n".join(compact) + closing + after

    label = "\nLịch sử hành động gần nhất trong phòng:\n"
    before, marker, tail = default_prompt.partition(label)
    history, closing, after = tail.partition("\n</room_context>")
    if marker and closing:
        default_prompt = before + marker + "\n".join(history.splitlines()[-2:]) + closing + after
    return default_prompt[:60000]
