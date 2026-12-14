"""Gate và Browser Tools phải xem cùng một phần tử sau khi lọc vùng."""
from __future__ import annotations

from harness.runtime.types import Action, RefItem, Snapshot


def resolve_target(snapshot: Snapshot, action: Action) -> tuple[RefItem | None, str]:
    refs = snapshot.get("refs") or []
    item = next((r for r in refs if r.get("ref") == action.get("ref")), None)
    if item is None:
        return None, "NOT_FOUND"
    matches = [r for r in refs if r.get("role") == item.get("role") and r.get("name") == item.get("name")]
    region = str(action.get("region") or "").strip()
    if len(matches) > 1:
        matches = [r for r in matches if region and r.get("region") == region]
        if len(matches) != 1:
            return None, "AMBIGUOUS_TARGET"
        item = matches[0]
    return item, "OK"
