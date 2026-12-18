"""Abstract base contract for pluggable NWU publisher adapters (clean-room AGPL-3.0-only)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class NoteDiffPlan:
    chapter_num: int
    preserved: list[dict[str, Any]] = field(default_factory=list)
    moved: list[dict[str, Any]] = field(default_factory=list)
    edited: list[dict[str, Any]] = field(default_factory=list)
    added: list[dict[str, Any]] = field(default_factory=list)
    deleted: list[dict[str, Any]] = field(default_factory=list)
    orphan_created_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "chapter_num": self.chapter_num,
            "preserved": self.preserved,
            "moved": self.moved,
            "edited": self.edited,
            "added": self.added,
            "deleted": self.deleted,
            "orphan_created_count": self.orphan_created_count,
            "create_count": len(self.added),
            "reuse_count": len(self.preserved) + len(self.moved) + len(self.edited),
        }


@dataclass(frozen=True)
class RemoteEditHunk:
    before: str
    after: str
    left_context: str
    right_context: str
    before_offset: int
    after_offset: int
    unique_in_after: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "before": self.before,
            "after": self.after,
            "left_context": self.left_context,
            "right_context": self.right_context,
            "before_offset": self.before_offset,
            "after_offset": self.after_offset,
            "unique_in_after": self.unique_in_after,
        }


@dataclass(frozen=True)
class RemoteEditDelta:
    target: dict[str, Any]
    before_sha256: str
    after_sha256: str
    before_content_sha256: str
    after_content_sha256: str
    hunks: list[RemoteEditHunk] = field(default_factory=list)
    source: str = "remote_editor"
    operation: str = ""
    reason: str = ""
    run_id: str | None = None
    recorded_at: str = ""
    title: dict[str, str] | None = None
    complete: dict[str, str] | None = None
    omitted_reason: str | None = None
    schema_version: int = 1

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "schema_version": self.schema_version,
            "source": self.source,
            "operation": self.operation,
            "run_id": self.run_id,
            "recorded_at": self.recorded_at,
            "reason": self.reason,
            "target": dict(self.target),
            "before_sha256": self.before_sha256,
            "after_sha256": self.after_sha256,
            "before_content_sha256": self.before_content_sha256,
            "after_content_sha256": self.after_content_sha256,
            "title": dict(self.title) if self.title is not None else None,
            "complete": dict(self.complete) if self.complete is not None else None,
            "hunks": [h.to_dict() for h in self.hunks],
        }
        if self.omitted_reason is not None:
            out["omitted_reason"] = self.omitted_reason
        return out


@dataclass(frozen=True)
class RemoteUndoPlan:
    status: str
    chapter_id: str
    revertible: list[dict[str, Any]] = field(default_factory=list)
    already_reverted: list[dict[str, Any]] = field(default_factory=list)
    unresolved: list[dict[str, Any]] = field(default_factory=list)
    candidate_row: dict[str, str] | None = None
    outside_unchanged: bool = True
    title_change: dict[str, Any] | None = None
    complete_change: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "chapter_id": self.chapter_id,
            "revertible": self.revertible,
            "already_reverted": self.already_reverted,
            "unresolved": self.unresolved,
            "candidate_row": dict(self.candidate_row) if self.candidate_row is not None else None,
            "outside_unchanged": self.outside_unchanged,
            "title_change": dict(self.title_change) if self.title_change is not None else None,
            "complete_change": dict(self.complete_change) if self.complete_change is not None else None,
        }


@dataclass(frozen=True)
class SyncPlan:
    adapter_name: str
    novel_id: str
    base_url: str
    dry_run: bool
    operations: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapter": self.adapter_name,
            "novel_id": self.novel_id,
            "base_url": self.base_url,
            "dry_run": self.dry_run,
            "preview_only": self.dry_run,
            "remote_authorized": False,
            "operation_count": len(self.operations),
            "operations": self.operations,
            "warnings": self.warnings,
        }


@dataclass(frozen=True)
class DeletePlan:
    adapter_name: str
    action: str
    comment_count: int
    deletes_whole_volume: bool
    target_chapters: list[int]
    comments: list[dict[str, Any]] = field(default_factory=list)
    direct_delete_targets: list[dict[str, Any]] = field(default_factory=list)
    result_state_on_apply: str = "deleted"
    conflicts: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapter": self.adapter_name,
            "action": self.action,
            "comment_count": self.comment_count,
            "deletes_whole_volume": self.deletes_whole_volume,
            "target_chapters": self.target_chapters,
            "comments": self.comments,
            "direct_delete_targets": self.direct_delete_targets,
            "result_state_on_apply": self.result_state_on_apply,
            "conflicts": self.conflicts,
        }


class PublisherAdapter(ABC):
    """Base interface implemented by site-specific publishing adapters."""

    adapter_name: str = "base"

    @abstractmethod
    def doctor(self, workspace: Path) -> dict[str, Any]:
        """Inspect optional runtime dependencies and config health without network writes."""

    @abstractmethod
    def plan_sync(
        self,
        workspace: Path,
        *,
        novel_id: str,
        chapters: list[dict[str, Any]],
        allow_title_change: bool = False,
        max_note_chars: int | None = None,
    ) -> SyncPlan:
        """Compute deterministic dry-run publish/update plan against local ledger."""

    @abstractmethod
    def plan_delete(
        self,
        targets: list[dict[str, Any]],
        *,
        volume_total_chapters: int | None = None,
        volume_url: str | None = None,
        reason: str = "",
    ) -> DeletePlan:
        """Compute policy-compliant delete plan (direct vs consolidated mod request)."""
