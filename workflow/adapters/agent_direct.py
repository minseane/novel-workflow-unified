"""Legacy v1 Lane B (`agent_direct`) W2 -> W3_DIRECT adapter bridge."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from workflow.adapters._base import (
    BaseAdapter,
    always_inject_cast_gender_block,
)


_CAST_HEADING_RE = re.compile(r"^ {0,3}#{1,6}\s+CAST\s*-\s*CHARACTER\s+GENDERS\b")
_FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def direct_cast(terms):
    return [t for t in terms if t.get("gender") not in ("unknown",None,"")
            or t.get("decision_status","").startswith("branch_")
            or any(t.get(k) for k in ("pronouns","address_notes","remark","nicknames","condition","source_context_short"))]


def _has_real_cast_heading(text: str) -> bool:
    """Return True only when text contains a real Markdown ATX '# CAST - CHARACTER GENDERS' heading (0..3 leading spaces, outside fenced/indented code)."""
    in_fence = False
    fence_char = ""
    fence_len = 0
    for ln in text.splitlines():
        fm = _FENCE_OPEN_RE.match(ln)
        if fm:
            marker = fm.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len and ln[fm.end():].strip() == "":
                in_fence = False
                fence_char = ""
                fence_len = 0
            continue
        if not in_fence and _CAST_HEADING_RE.match(ln):
            return True
    return False


class AgentDirectAdapter(BaseAdapter):
    adapter_id = "agent_direct"
    lane = "agent_direct"

    def serialize_delivery(
        self,
        *,
        out_dir: Path,
        source_clean_path: Path,
        master_glossary: dict[str, Any],
        novel_profile: dict[str, Any],
        style_text: str,
        batch_id: str,
        adapter_config: dict[str, Any] | None = None,
    ) -> dict[str, Path]:
        if master_glossary.get("schema_version") == 2:
            # Current Direct input belongs to batch.w3-next. No parallel delivery.
            return {}
        out_dir.mkdir(parents=True, exist_ok=True)
        src_bytes = source_clean_path.read_bytes()
        src_text = src_bytes.decode("utf-8", errors="strict")
        cast_block = always_inject_cast_gender_block(direct_cast(master_glossary.get("terms", [])), source_text=src_text)
        clean_style_text = style_text.replace("\r\n", "\n").replace("\r", "\n").strip()
        parts = [f"# Lane B W3_DIRECT Brief ({novel_profile.get('novel_id', 'novel')} / {batch_id})",
                 clean_style_text]
        if cast_block.strip():
            if _has_real_cast_heading(clean_style_text):
                existing = set(clean_style_text.splitlines())
                cast_block = "\n".join(s for s in cast_block.splitlines() if s.startswith("- ") and s not in existing)
            if cast_block:
                parts.append(cast_block.strip())
        dest_brief = out_dir / "W3_DIRECT_BRIEF.md"
        dest_brief.write_text("\n\n".join(p for p in parts if p) + "\n", encoding="utf-8", newline="\n")
        return {"brief":dest_brief}

    def verify_delivery(
        self,
        *,
        delivery_dir: Path,
        master_glossary: dict[str, Any],
        novel_profile: dict[str, Any],
        w2_decisions: dict[str, Any] | None = None,
        expected_source_sha: str | None = None,
    ) -> list[str]:
        if master_glossary.get("schema_version") == 2:
            return ["Use integrity verify-w2-delivery on the current Direct batch"]
        brief = delivery_dir / "W3_DIRECT_BRIEF.md"
        if not brief.is_file() or not brief.read_text(encoding="utf-8").strip():
            return ["W3_DIRECT_BRIEF_MISSING"]
        return []

    def expected_delivery_files(self, delivery_dir):
        return ["W3_DIRECT_BRIEF.md"]

    def primary_glossary_filename(self, delivery_dir):
        return None

    def primary_style_filename(self, delivery_dir):
        return "W3_DIRECT_BRIEF.md"
