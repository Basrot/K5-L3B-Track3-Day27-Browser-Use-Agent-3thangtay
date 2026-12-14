"""Rút gọn prompt, giữ nguyên dữ kiện và tham chiếu của lần quan sát hiện tại."""
from __future__ import annotations

import json
from typing import Any, Mapping

from harness.runtime.types import Snapshot, StepContext


def compress_context(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    default_prompt: str,
) -> str:
    before, marker, tail = default_prompt.rpartition("\ninteractive_refs:\n")
    refs_text, closing, after = tail.partition("\n</current_snapshot>")
    if marker and closing:
        try:
            refs = json.loads(refs_text)
        except ValueError:
            pass
        else:
            default_prompt = before + marker + json.dumps(
                refs, ensure_ascii=False, separators=(",", ":")
            ) + closing + after

    label = "\nLịch sử hành động gần nhất trong phòng:\n"
    before, marker, tail = default_prompt.partition(label)
    history, closing, after = tail.partition("\n</room_context>")
    if marker and closing:
        default_prompt = before + marker + "\n".join(history.splitlines()[-4:]) + closing + after
    return default_prompt
