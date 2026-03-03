"""Drive indexer with BFS traversal and rate limiting.

Implements recursive Drive crawling with:
- Breadth-first traversal for natural checkpoint boundaries
- Automatic retry with exponential backoff for rate limits
- Pagination handling for large folders
- Support for both My Drive and Shared Drives
"""

import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any, Callable, Iterator, Optional

from googleapiclient.errors import HttpError
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_random_exponential,
)

from gsift.core.drive import DriveService
from gsift.crawler.checkpoint import CheckpointStore

if TYPE_CHECKING:
    from gsift.storage.metadata import SQLiteMetadataStore


def _is_shared_drive_id(id_str: str) -> bool:
    """Check if an ID looks like a shared drive ID.

    Shared drive IDs start with '0A' and are typically 19 characters.
    Folder/file IDs are typically 33+ characters.
    """
    return id_str.startswith("0A") and len(id_str) < 25

logger = logging.getLogger(__name__)

# Fields to request from files.list() API
FILE_FIELDS = ",".join([
    "id",
    "name",
    "mimeType",
    "parents",
    "size",
    "createdTime",
    "modifiedTime",
    "webViewLink",
    "md5Checksum",
    "driveId",
    "permissions(id,type,role,emailAddress,domain,displayName,"
    "expirationTime,deleted,permissionDetails(permissionType,role,inherited,inheritedFrom))",
])


def _parse_datetime(value: Optional[str]) -> Optional[datetime]:
    """Parse ISO datetime string from Drive API."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None

FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"
SHORTCUT_MIME_TYPE = "application/vnd.google-apps.shortcut"


def is_retryable_error(exception: BaseException) -> bool:
    """Check if error should trigger retry.

    Retries on:
    - 429 Too Many Requests
    - 5xx Server errors
    - 403 with userRateLimitExceeded reason
    """
    if isinstance(exception, HttpError):
        status = exception.resp.status
        if status in (429, 500, 502, 503, 504):
            return True
        if status == 403 and b"userRateLimitExceeded" in exception.content:
            return True
    return False


@dataclass
class FolderTask:
    """A folder queued for processing."""

    folder_id: str
    path: str
    depth: int


@dataclass
class CrawlStats:
    """Statistics from a crawl run."""

    files_found: int = 0
    folders_processed: int = 0
    errors: int = 0
    started_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None

    @property
    def duration_seconds(self) -> float:
        """Duration of crawl in seconds."""
        end = self.completed_at or datetime.utcnow()
        return (end - self.started_at).total_seconds()


class DriveIndexer:
    """Crawls Google Drive folders using BFS with checkpoint support.

    Features:
    - Breadth-first traversal for folder-level checkpointing
    - Automatic retry with exponential backoff on rate limits
    - Pagination for large folders
    - Resume capability via checkpoint store
    """

    def __init__(
        self,
        drive_service: DriveService,
        checkpoint_store: CheckpointStore,
        metadata_store: Optional["SQLiteMetadataStore"] = None,
        page_size: int = 100,
        on_file: Optional[Callable[[dict], None]] = None,
        verbose: bool = False,
    ) -> None:
        """Initialize the indexer.

        Args:
            drive_service: Authenticated Drive API service.
            checkpoint_store: Store for checkpoint state.
            metadata_store: Optional store for persisting file metadata.
            page_size: Number of files per API request (1-1000).
            on_file: Callback invoked for each file discovered.
            verbose: Whether to log progress messages.
        """
        self.drive = drive_service
        self.checkpoint = checkpoint_store
        self.metadata_store = metadata_store
        self.page_size = min(max(page_size, 1), 1000)
        self.on_file = on_file
        self.verbose = verbose
        self._stats = CrawlStats()

    def _resolve_permissions(self, file_item: dict) -> list[dict]:
        """Get permissions for a file, fetching separately if needed.

        For Shared Drive files, permissions often aren't returned inline
        with files.list(), so we fetch them via permissions.list().

        Args:
            file_item: File metadata from files.list().

        Returns:
            List of permission dictionaries.
        """
        # Check if permissions were returned inline
        inline_perms = file_item.get("permissions", [])
        if inline_perms:
            return inline_perms

        # For Shared Drive files without inline permissions, fetch separately
        if file_item.get("driveId"):
            return self._get_file_permissions(file_item["id"])

        return []

    @retry(
        retry=retry_if_exception(is_retryable_error),
        wait=wait_random_exponential(multiplier=1, min=1, max=60),
        stop=stop_after_attempt(6),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def _get_file_permissions(self, file_id: str) -> list[dict]:
        """Fetch permissions for a file separately.

        Required for Shared Drive files where permissions aren't returned
        inline with files.list().

        Args:
            file_id: Google Drive file ID.

        Returns:
            List of permission dictionaries.
        """
        try:
            response = (
                self.drive.service.permissions()
                .list(
                    fileId=file_id,
                    supportsAllDrives=True,
                    fields="permissions(id,type,role,emailAddress,domain,displayName,"
                           "expirationTime,deleted,permissionDetails)",
                )
                .execute()
            )
            return response.get("permissions", [])
        except HttpError as e:
            # Log but don't fail - permissions are non-critical
            logger.debug(f"Could not fetch permissions for {file_id}: {e}")
            return []

    @retry(
        retry=retry_if_exception(is_retryable_error),
        wait=wait_random_exponential(multiplier=1, min=1, max=60),
        stop=stop_after_attempt(6),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def _list_files(
        self,
        folder_id: str,
        page_token: Optional[str] = None,
        is_shared_drive_root: bool = False,
    ) -> dict[str, Any]:
        """List files in a folder with retry on rate limits.

        Args:
            folder_id: Google Drive folder ID or shared drive ID.
            page_token: Pagination token for continuation.
            is_shared_drive_root: If True, query shared drive root using corpora=drive.

        Returns:
            API response with 'files' list and optional 'nextPageToken'.
        """
        if is_shared_drive_root:
            # Query shared drive root - use corpora=drive and driveId
            return (
                self.drive.service.files()
                .list(
                    q="trashed=false",
                    corpora="drive",
                    driveId=folder_id,
                    pageSize=self.page_size,
                    fields=f"nextPageToken, files({FILE_FIELDS})",
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True,
                    pageToken=page_token,
                )
                .execute()
            )
        else:
            # Normal folder query
            return (
                self.drive.service.files()
                .list(
                    q=f"'{folder_id}' in parents and trashed=false",
                    pageSize=self.page_size,
                    fields=f"nextPageToken, files({FILE_FIELDS})",
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True,
                    pageToken=page_token,
                )
                .execute()
            )

    def _process_folder(self, task: FolderTask) -> Iterator[FolderTask]:
        """Process a single folder, yielding child folder tasks.

        Args:
            task: Folder task to process.

        Yields:
            FolderTask for each child folder discovered.
        """
        if self.verbose:
            logger.info(f"Processing folder: {task.path} (depth={task.depth})")

        self.checkpoint.mark_in_progress(task.folder_id)
        page_token = None
        files_in_folder = 0

        # Detect if this is a shared drive root (depth 0 and ID looks like shared drive)
        is_shared_drive_root = task.depth == 0 and _is_shared_drive_id(task.folder_id)

        try:
            while True:
                # Fetch page of files
                response = self._list_files(task.folder_id, page_token, is_shared_drive_root)
                files = response.get("files", [])

                for file_item in files:
                    files_in_folder += 1
                    self._stats.files_found += 1

                    # Build file path
                    file_path = f"{task.path}{file_item['name']}"
                    if file_item["mimeType"] == FOLDER_MIME_TYPE:
                        file_path += "/"

                    # Add path to file data
                    file_item["_path"] = file_path

                    # Invoke callback
                    if self.on_file:
                        self.on_file(file_item)

                    # Store file metadata with permissions
                    if self.metadata_store:
                        self.metadata_store.upsert_file_with_permissions(
                            file_id=file_item["id"],
                            metadata={
                                "name": file_item.get("name", ""),
                                "mime_type": file_item.get("mimeType", ""),
                                "path": file_path,
                                "parent_id": (file_item.get("parents") or [None])[0],
                                "drive_id": file_item.get("driveId"),
                                "size_bytes": (
                                    int(file_item["size"])
                                    if file_item.get("size")
                                    else None
                                ),
                                "created_time": _parse_datetime(
                                    file_item.get("createdTime")
                                ),
                                "modified_time": _parse_datetime(
                                    file_item.get("modifiedTime")
                                ),
                                "md5_checksum": file_item.get("md5Checksum"),
                                "web_view_link": file_item.get("webViewLink"),
                            },
                            permissions=self._resolve_permissions(file_item),
                        )

                    # Queue child folders (but not shortcuts - they can cause loops)
                    if file_item["mimeType"] == FOLDER_MIME_TYPE:
                        child_task = FolderTask(
                            folder_id=file_item["id"],
                            path=file_path,
                            depth=task.depth + 1,
                        )
                        self.checkpoint.add_folder(
                            child_task.folder_id,
                            child_task.path,
                            child_task.depth,
                        )
                        yield child_task

                # Check for more pages
                page_token = response.get("nextPageToken")
                if page_token:
                    # Save checkpoint with page token for resume
                    self.checkpoint.update_progress(
                        task.folder_id, files_in_folder, page_token
                    )
                else:
                    break

            # Folder complete
            self.checkpoint.mark_completed(task.folder_id, files_in_folder)
            self._stats.folders_processed += 1

            if self.verbose:
                logger.info(
                    f"Completed folder: {task.path} ({files_in_folder} files)"
                )

        except Exception as e:
            self.checkpoint.mark_failed(task.folder_id, str(e))
            self._stats.errors += 1
            logger.error(f"Failed to process folder {task.path}: {e}")
            raise

    def crawl(
        self,
        root_folders: list[tuple[str, str]],
    ) -> CrawlStats:
        """Crawl specified Drive folders using BFS.

        Args:
            root_folders: List of (folder_id, label) tuples. The label is used
                as the root path prefix (e.g., "My Drive" -> "/My Drive/...").

        Returns:
            CrawlStats with summary of crawl results.
        """
        self._stats = CrawlStats()

        # Initialize queue with root folders
        queue: deque[FolderTask] = deque()

        for folder_id, label in root_folders:
            # Use label as root path prefix
            root_path = f"/{label}/"

            # Store root folder itself so incremental sync can find it
            if self.metadata_store:
                self.metadata_store.upsert_file_with_permissions(
                    file_id=folder_id,
                    metadata={
                        "name": label,
                        "mime_type": FOLDER_MIME_TYPE,
                        "path": root_path,
                        "parent_id": None,
                        "drive_id": folder_id if _is_shared_drive_id(folder_id) else None,
                    },
                    permissions=[],  # Root permissions inherited by children
                )

            # Check if already completed (resume case)
            if not self.checkpoint.is_completed(folder_id):
                task = FolderTask(folder_id=folder_id, path=root_path, depth=0)
                self.checkpoint.add_folder(folder_id, root_path, 0)
                queue.append(task)

        # Also add any pending folders from previous run (resume)
        for folder_id, path, depth in self.checkpoint.get_pending_folders():
            if not any(t.folder_id == folder_id for t in queue):
                queue.append(FolderTask(folder_id, path, depth))

        if self.verbose:
            logger.info(f"Starting crawl with {len(queue)} root folders")

        # BFS traversal
        while queue:
            task = queue.popleft()

            # Skip if already completed (may have been added multiple ways)
            if self.checkpoint.is_completed(task.folder_id):
                continue

            # Process folder and queue children
            for child_task in self._process_folder(task):
                queue.append(child_task)

        self._stats.completed_at = datetime.utcnow()

        if self.verbose:
            logger.info(
                f"Crawl complete: {self._stats.files_found} files, "
                f"{self._stats.folders_processed} folders, "
                f"{self._stats.errors} errors, "
                f"{self._stats.duration_seconds:.1f}s"
            )

        return self._stats

    @property
    def stats(self) -> CrawlStats:
        """Get current crawl statistics."""
        return self._stats
