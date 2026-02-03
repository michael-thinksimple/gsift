"""Incremental sync using Google Drive Changes API.

Efficiently updates the index by fetching only changes since the last sync,
classifying them, and applying the appropriate updates.
"""

import hashlib
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Callable, Optional

from googleapiclient.errors import HttpError

if TYPE_CHECKING:
    from gsift.core.drive import DriveService
    from gsift.storage.metadata import SQLiteMetadataStore
    from gsift.storage.vectors import ChromaVectorStore

logger = logging.getLogger(__name__)


class ChangeAction(Enum):
    """Actions to take for a detected change."""
    ADD = "add"                     # New file: full processing
    UPDATE_METADATA = "update"      # Moved file: update path only
    REPROCESS = "reprocess"         # Renamed/modified: re-embed
    DELETE = "delete"               # Trashed: remove from index
    SKIP = "skip"                   # Not in indexed paths


@dataclass
class ProcessedChange:
    """Result of processing a single change."""
    file_id: str
    action: ChangeAction
    file_data: Optional[dict] = None
    old_name: Optional[str] = None
    old_path: Optional[str] = None
    error: Optional[str] = None


@dataclass
class SyncStats:
    """Statistics from an incremental sync run."""
    added: int = 0
    updated: int = 0
    deleted: int = 0
    reprocessed: int = 0
    skipped: int = 0
    failed: int = 0
    is_incremental: bool = True
    duration_seconds: float = 0.0
    started_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None

    def format_summary(self) -> str:
        """Format as human-readable summary."""
        parts = []
        if self.added > 0:
            parts.append(f"{self.added} new")
        if self.updated > 0:
            parts.append(f"{self.updated} updated")
        if self.deleted > 0:
            parts.append(f"{self.deleted} deleted")
        if self.reprocessed > 0:
            parts.append(f"{self.reprocessed} reprocessed")
        if not parts:
            return "No changes"
        return ", ".join(parts)

    def to_dict(self) -> dict:
        """Convert to dict for JSON output."""
        return {
            "status": "success" if self.failed == 0 else "partial",
            "mode": "incremental" if self.is_incremental else "full",
            "added": self.added,
            "updated": self.updated,
            "deleted": self.deleted,
            "reprocessed": self.reprocessed,
            "skipped": self.skipped,
            "failed": self.failed,
            "duration_seconds": self.duration_seconds,
        }


def hash_paths(paths: list[str]) -> str:
    """Create SHA256 hash of sorted paths for change detection."""
    sorted_paths = sorted(paths)
    content = "|".join(sorted_paths)
    return hashlib.sha256(content.encode()).hexdigest()


class IncrementalSync:
    """Orchestrates incremental sync using Changes API.

    Features:
    - Classifies changes (add, update, delete, reprocess)
    - Handles 410 errors with fallback to full re-index
    - Batched processing with intermediate commits
    - Progress callbacks for UI updates
    """

    BATCH_SIZE = 50  # Per RESEARCH.md recommendation

    def __init__(
        self,
        drive_service: "DriveService",
        metadata_store: "SQLiteMetadataStore",
        vector_store: Optional["ChromaVectorStore"] = None,
        indexed_paths: Optional[list[str]] = None,
        on_progress: Optional[Callable[[int, int], None]] = None,
        verbose: bool = False,
    ) -> None:
        """Initialize incremental sync.

        Args:
            drive_service: Authenticated Drive API service.
            metadata_store: SQLite store for file metadata.
            vector_store: ChromaDB store for embeddings (optional).
            indexed_paths: List of Drive path/folder IDs being indexed.
            on_progress: Callback(processed, total) for progress updates.
            verbose: Enable verbose logging.
        """
        self.drive = drive_service
        self.metadata_store = metadata_store
        self.vector_store = vector_store
        self.indexed_paths = indexed_paths or []
        self.on_progress = on_progress
        self.verbose = verbose
        self._stats = SyncStats()
        self._indexed_folder_ids: set[str] = set()

    def should_do_incremental(self, force_full: bool = False) -> tuple[bool, str]:
        """Determine if incremental sync is possible.

        Args:
            force_full: User requested --full flag.

        Returns:
            Tuple of (can_do_incremental, reason_if_not).
        """
        if force_full:
            return False, "Full re-index requested (--full)"

        sync_state = self.metadata_store.get_sync_state()

        if sync_state is None or sync_state.get("change_token") is None:
            return False, "No sync token found. Performing initial full index."

        # Check if indexed paths changed
        current_hash = hash_paths(self.indexed_paths)
        stored_hash = sync_state.get("indexed_path_hash")

        if stored_hash and stored_hash != current_hash:
            return False, "Index paths changed since last sync. Performing full re-index."

        return True, ""

    def classify_change(
        self,
        change: dict,
    ) -> ProcessedChange:
        """Classify a change and determine required action.

        Per CONTEXT.md decisions:
        - Moved files: update metadata only (same file ID keeps embeddings)
        - Renamed files: re-generate embedding (composition changes)
        - Trashed files: remove from index entirely
        - Permission changes: sync permissions on any changed file
        """
        file_id = change.get("fileId")
        removed = change.get("removed", False)
        file_data = change.get("file")

        # Handle removed/trashed
        if removed:
            return ProcessedChange(file_id=file_id, action=ChangeAction.DELETE)

        if file_data and file_data.get("trashed"):
            return ProcessedChange(file_id=file_id, action=ChangeAction.DELETE)

        # No file data means we can't process
        if not file_data:
            return ProcessedChange(file_id=file_id, action=ChangeAction.SKIP)

        # Check if file is in indexed paths
        # (For now, process all changes - path filtering done by caller)

        # Check if file exists in our index
        existing = self.metadata_store.get_file(file_id)

        # New file
        if existing is None:
            return ProcessedChange(
                file_id=file_id,
                action=ChangeAction.ADD,
                file_data=file_data,
            )

        # Existing file - determine what changed
        old_name = existing.get("name")
        new_name = file_data.get("name")
        old_path = existing.get("path", "")

        # Name changed = re-embed (per CONTEXT.md: path+name+summary composition changes)
        if old_name != new_name:
            return ProcessedChange(
                file_id=file_id,
                action=ChangeAction.REPROCESS,
                file_data=file_data,
                old_name=old_name,
                old_path=old_path,
            )

        # Content changed (md5 checksum different)
        old_md5 = existing.get("md5_checksum")
        new_md5 = file_data.get("md5Checksum")
        if old_md5 and new_md5 and old_md5 != new_md5:
            return ProcessedChange(
                file_id=file_id,
                action=ChangeAction.REPROCESS,
                file_data=file_data,
                old_name=old_name,
                old_path=old_path,
            )

        # Otherwise just update metadata (moved, permission changes, etc.)
        return ProcessedChange(
            file_id=file_id,
            action=ChangeAction.UPDATE_METADATA,
            file_data=file_data,
            old_path=old_path,
        )

    def _build_path_for_file(self, file_data: dict) -> str:
        """Build file path from parents.

        Note: For incremental sync, we may not have full path info.
        Use the existing path if available, otherwise use parent info.
        """
        parents = file_data.get("parents", [])
        name = file_data.get("name", "unknown")

        if not parents:
            return f"/{name}"

        # Try to get parent path from our index
        parent_id = parents[0]
        parent = self.metadata_store.get_file(parent_id)

        if parent and parent.get("path"):
            parent_path = parent["path"]
            if not parent_path.endswith("/"):
                parent_path += "/"
            return f"{parent_path}{name}"

        # Fallback: just use the name
        return f"/{name}"

    def _parse_datetime(self, value: Optional[str]) -> Optional[datetime]:
        """Parse ISO datetime string from Drive API."""
        if not value:
            return None
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    def process_change(self, change: ProcessedChange) -> bool:
        """Process a single classified change.

        Returns:
            True if successful, False if failed.
        """
        try:
            if change.action == ChangeAction.DELETE:
                self.metadata_store.delete_file(change.file_id)
                if self.vector_store:
                    try:
                        self.vector_store.delete(change.file_id)
                    except Exception:
                        pass  # May not exist in vector store
                self._stats.deleted += 1
                if self.verbose:
                    logger.info(f"Deleted: {change.file_id}")
                return True

            elif change.action == ChangeAction.SKIP:
                self._stats.skipped += 1
                return True

            elif change.action == ChangeAction.ADD:
                file_data = change.file_data
                path = self._build_path_for_file(file_data)
                if file_data.get("mimeType") == "application/vnd.google-apps.folder":
                    path += "/"

                self.metadata_store.upsert_file_with_permissions(
                    file_id=change.file_id,
                    metadata={
                        "name": file_data.get("name", ""),
                        "mime_type": file_data.get("mimeType", ""),
                        "path": path,
                        "parent_id": (file_data.get("parents") or [None])[0],
                        "drive_id": file_data.get("driveId"),
                        "size_bytes": (
                            int(file_data["size"])
                            if file_data.get("size")
                            else None
                        ),
                        "created_time": self._parse_datetime(file_data.get("createdTime")),
                        "modified_time": self._parse_datetime(file_data.get("modifiedTime")),
                        "md5_checksum": file_data.get("md5Checksum"),
                        "web_view_link": file_data.get("webViewLink"),
                    },
                    permissions=file_data.get("permissions", []),
                )
                self._stats.added += 1
                if self.verbose:
                    logger.info(f"Added: {file_data.get('name')} at {path}")
                return True

            elif change.action == ChangeAction.UPDATE_METADATA:
                file_data = change.file_data
                path = self._build_path_for_file(file_data)
                if file_data.get("mimeType") == "application/vnd.google-apps.folder":
                    path += "/"

                self.metadata_store.upsert_file_with_permissions(
                    file_id=change.file_id,
                    metadata={
                        "name": file_data.get("name", ""),
                        "mime_type": file_data.get("mimeType", ""),
                        "path": path,
                        "parent_id": (file_data.get("parents") or [None])[0],
                        "drive_id": file_data.get("driveId"),
                        "size_bytes": (
                            int(file_data["size"])
                            if file_data.get("size")
                            else None
                        ),
                        "created_time": self._parse_datetime(file_data.get("createdTime")),
                        "modified_time": self._parse_datetime(file_data.get("modifiedTime")),
                        "md5_checksum": file_data.get("md5Checksum"),
                        "web_view_link": file_data.get("webViewLink"),
                    },
                    permissions=file_data.get("permissions", []),
                )
                self._stats.updated += 1
                if self.verbose:
                    logger.info(f"Updated: {file_data.get('name')}")
                return True

            elif change.action == ChangeAction.REPROCESS:
                file_data = change.file_data
                path = self._build_path_for_file(file_data)
                if file_data.get("mimeType") == "application/vnd.google-apps.folder":
                    path += "/"

                # Update metadata
                self.metadata_store.upsert_file_with_permissions(
                    file_id=change.file_id,
                    metadata={
                        "name": file_data.get("name", ""),
                        "mime_type": file_data.get("mimeType", ""),
                        "path": path,
                        "parent_id": (file_data.get("parents") or [None])[0],
                        "drive_id": file_data.get("driveId"),
                        "size_bytes": (
                            int(file_data["size"])
                            if file_data.get("size")
                            else None
                        ),
                        "created_time": self._parse_datetime(file_data.get("createdTime")),
                        "modified_time": self._parse_datetime(file_data.get("modifiedTime")),
                        "md5_checksum": file_data.get("md5Checksum"),
                        "web_view_link": file_data.get("webViewLink"),
                    },
                    permissions=file_data.get("permissions", []),
                )

                # Reset processing status to pending for re-extraction
                self.metadata_store.update_processing_status(
                    file_id=change.file_id,
                    extraction_status="pending",
                    summary_status="pending",
                )
                self.metadata_store.update_embedding_status(
                    file_id=change.file_id,
                    embedding_status="pending",
                )

                self._stats.reprocessed += 1
                if self.verbose:
                    logger.info(f"Marked for reprocessing: {file_data.get('name')}")
                return True

            return True

        except Exception as e:
            logger.error(f"Failed to process change {change.file_id}: {e}")
            self.metadata_store.add_to_retry_queue(
                file_id=change.file_id,
                operation=change.action.value,
                error_message=str(e),
                file_data=change.file_data,
            )
            self._stats.failed += 1
            return False

    def sync(
        self,
        page_token: str,
        dry_run: bool = False,
    ) -> tuple[SyncStats, Optional[str]]:
        """Run incremental sync from the given token.

        Args:
            page_token: Token from previous sync.
            dry_run: If True, classify changes but don't apply them.

        Returns:
            Tuple of (stats, new_token). new_token is None if sync failed.

        Raises:
            HttpError: On 410 error (caller should handle with full re-index).
        """
        self._stats = SyncStats(is_incremental=True)
        new_token = None
        all_changes: list[ProcessedChange] = []

        try:
            # Collect all changes first
            for changes_batch, batch_token in self.drive.list_changes(page_token):
                for change in changes_batch:
                    classified = self.classify_change(change)
                    all_changes.append(classified)

                if batch_token:
                    new_token = batch_token

            total = len(all_changes)
            if self.verbose:
                logger.info(f"Found {total} changes to process")

            if dry_run:
                # Just count without applying
                for change in all_changes:
                    if change.action == ChangeAction.ADD:
                        self._stats.added += 1
                    elif change.action == ChangeAction.UPDATE_METADATA:
                        self._stats.updated += 1
                    elif change.action == ChangeAction.DELETE:
                        self._stats.deleted += 1
                    elif change.action == ChangeAction.REPROCESS:
                        self._stats.reprocessed += 1
                    elif change.action == ChangeAction.SKIP:
                        self._stats.skipped += 1
                # Don't update token on dry-run
                new_token = None
            else:
                # Process in batches
                for i, change in enumerate(all_changes):
                    self.process_change(change)

                    if self.on_progress and total > 0:
                        self.on_progress(i + 1, total)

            self._stats.completed_at = datetime.utcnow()
            self._stats.duration_seconds = (
                self._stats.completed_at - self._stats.started_at
            ).total_seconds()

            return self._stats, new_token

        except HttpError as e:
            if e.resp.status == 410:
                # Token expired/invalid - raise for caller to handle
                logger.warning("Change token expired or invalid (410 error)")
                raise
            raise

    def process_retry_queue(self) -> int:
        """Process files in the retry queue.

        Returns:
            Number of successfully retried files.
        """
        queue = self.metadata_store.get_retry_queue()
        success_count = 0

        for entry in queue:
            file_id = entry["file_id"]
            operation = entry["operation"]
            file_data = entry.get("file_data")

            # Create a synthetic change for processing
            if operation == "delete":
                change = ProcessedChange(file_id=file_id, action=ChangeAction.DELETE)
            elif file_data:
                action = ChangeAction.ADD if operation == "add" else ChangeAction.REPROCESS
                change = ProcessedChange(
                    file_id=file_id,
                    action=action,
                    file_data=file_data,
                )
            else:
                # Can't retry without data
                continue

            if self.process_change(change):
                self.metadata_store.remove_from_retry_queue(file_id)
                success_count += 1

        return success_count

    @property
    def stats(self) -> SyncStats:
        """Get current sync statistics."""
        return self._stats
