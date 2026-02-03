# Phase 8: Incremental Sync - Research

**Researched:** 2026-02-03
**Domain:** Google Drive Changes API, incremental synchronization, change detection, progress reporting
**Confidence:** HIGH

## Summary

This research covers the implementation of incremental synchronization for the gsift indexer using Google Drive's Changes API. The Changes API provides an efficient mechanism to detect file modifications, additions, deletions, and permission changes since the last sync, eliminating the need for full re-crawls.

The standard approach uses:
- **Google Drive Changes API v3** for detecting changes since last sync
- **Page token persistence** to track sync state between runs
- **Rich progress bars** (via Typer/Rich integration) for visual feedback
- **SQLite retry queue** for tracking failed operations across sync runs
- **Batching** for processing large change sets efficiently

The implementation integrates with the existing `gsift index` command, auto-detecting whether to perform incremental or full sync based on the presence of a stored change token.

**Primary recommendation:** Store the change token (startPageToken) in SQLite alongside a retry queue for failed file IDs. Use `changes.list()` with `includeRemoved=true` and `supportsAllDrives=true` to capture all change types. On token invalidation (410 error), warn and fall back to full re-index automatically.

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| google-api-python-client | 2.188.0+ | Changes API access | Official Google library, already in project |
| google-auth | 2.x | Service account auth | Already in project from Phase 2 |
| tenacity | 8.x | Retry with backoff | Already in project from Phase 2 |
| rich | 13.x+ | Progress bars | Typer dependency, beautiful progress display |
| SQLAlchemy | 2.0+ | Token/retry persistence | Already in project |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| typer | 0.9+ | CLI with progress | Already in project, has progressbar() builtin |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Rich progress | tqdm | tqdm is 5x faster but less visually appealing; Rich already a dependency |
| SQLite retry queue | JSON file | SQLite provides atomic updates, concurrent access, structured queries |
| Token in SQLite | Token in config | SQLite is profile-isolated, matches existing data patterns |

**Installation:**
No new dependencies required - all libraries already in project.

## Architecture Patterns

### Recommended Project Structure

```
src/gsift/
├── core/
│   ├── config.py         # Add SyncConfig model (token storage path, batching)
│   └── drive.py          # Add changes API methods
├── crawler/
│   ├── indexer.py        # Existing - extend with incremental mode
│   ├── checkpoint.py     # Existing
│   └── sync.py           # NEW: Incremental sync orchestration
├── storage/
│   ├── models.py         # Add SyncState, RetryQueue models
│   └── metadata.py       # Add methods for handling deletes, moves
└── cli/
    └── main.py           # Modify index command for auto-detect
```

### Pattern 1: Change Token Management

**What:** Persist and retrieve the startPageToken for incremental sync.
**When to use:** Every sync operation (store after successful sync, retrieve at start).

```python
# Source: Google Drive API Reference
from datetime import datetime
from sqlalchemy import String, Text, DateTime
from sqlalchemy.orm import Mapped, mapped_column

class SyncState(Base):
    """Track sync state for incremental updates."""
    __tablename__ = "sync_state"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    change_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_sync_time: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    last_full_sync_time: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    indexed_path_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
```

### Pattern 2: Getting Initial Start Token

**What:** Retrieve the starting page token for change tracking.
**When to use:** After a full index completes, or when no token exists.

```python
# Source: Google Drive API - changes.getStartPageToken
def get_start_page_token(service, drive_id: Optional[str] = None) -> str:
    """Get starting page token for tracking future changes.

    Args:
        service: Authenticated Drive service.
        drive_id: Optional shared drive ID for scoped tokens.

    Returns:
        Page token string (doesn't expire).
    """
    params = {
        "supportsAllDrives": True,
    }
    if drive_id:
        params["driveId"] = drive_id

    response = service.changes().getStartPageToken(**params).execute()
    return response.get("startPageToken")
```

### Pattern 3: Listing Changes with Pagination

**What:** Retrieve all changes since the stored token.
**When to use:** At the start of an incremental sync.

```python
# Source: Google Drive API - changes.list
from typing import Iterator, Tuple

def list_changes(
    service,
    page_token: str,
    include_removed: bool = True,
) -> Iterator[Tuple[list, str]]:
    """Iterate through all changes since the given token.

    Yields:
        Tuple of (changes list, new_start_page_token or None).
        The final yield includes the new start token for next sync.
    """
    while page_token:
        response = service.changes().list(
            pageToken=page_token,
            includeRemoved=include_removed,  # Include deleted files
            includeItemsFromAllDrives=True,
            supportsAllDrives=True,
            fields=(
                "nextPageToken,newStartPageToken,"
                "changes(fileId,removed,time,changeType,file(id,name,mimeType,"
                "parents,size,createdTime,modifiedTime,webViewLink,md5Checksum,"
                "driveId,trashed,permissions(id,type,role,emailAddress,domain,"
                "displayName,expirationTime,deleted,"
                "permissionDetails(permissionType,role,inherited,inheritedFrom))))"
            ),
            pageSize=100,
        ).execute()

        changes = response.get("changes", [])
        new_start_token = response.get("newStartPageToken")

        yield changes, new_start_token

        page_token = response.get("nextPageToken")
```

### Pattern 4: Processing Individual Changes

**What:** Handle each change according to its type.
**When to use:** For each change returned from changes.list().

```python
# Source: Synthesized from Drive API and user decisions
from dataclasses import dataclass
from enum import Enum

class ChangeAction(Enum):
    """Actions to take for a detected change."""
    UPDATE_METADATA = "update_metadata"     # Moved file: update path only
    REPROCESS = "reprocess"                 # Renamed/modified: re-embed
    DELETE = "delete"                       # Trashed: remove from index
    ADD = "add"                             # New file: full processing
    SKIP = "skip"                           # Not in indexed paths

@dataclass
class ProcessedChange:
    """Result of processing a single change."""
    file_id: str
    action: ChangeAction
    file_data: Optional[dict] = None
    error: Optional[str] = None

def classify_change(
    change: dict,
    existing_file: Optional[dict],
    indexed_paths: list[str],
) -> ProcessedChange:
    """Classify a change and determine required action.

    Per user decisions:
    - Moved files: update metadata only (same file ID keeps embeddings)
    - Renamed files: re-generate embedding (composition changes)
    - Trashed files: remove from index entirely
    - Permission changes: sync permissions
    """
    file_id = change.get("fileId")
    removed = change.get("removed", False)
    file_data = change.get("file")

    # Handle removed/trashed
    if removed or (file_data and file_data.get("trashed")):
        return ProcessedChange(file_id=file_id, action=ChangeAction.DELETE)

    # No file data means we can't process
    if not file_data:
        return ProcessedChange(file_id=file_id, action=ChangeAction.SKIP)

    # Check if file is in indexed paths
    parents = file_data.get("parents", [])
    # ... path checking logic ...

    # New file
    if existing_file is None:
        return ProcessedChange(
            file_id=file_id,
            action=ChangeAction.ADD,
            file_data=file_data,
        )

    # Check what changed
    old_name = existing_file.get("name")
    new_name = file_data.get("name")
    old_path = existing_file.get("path", "")

    # Name changed = re-embed (per user decision)
    if old_name != new_name:
        return ProcessedChange(
            file_id=file_id,
            action=ChangeAction.REPROCESS,
            file_data=file_data,
        )

    # Only path changed (moved) = update metadata only (per user decision)
    # ... detect via parent comparison ...

    return ProcessedChange(
        file_id=file_id,
        action=ChangeAction.UPDATE_METADATA,
        file_data=file_data,
    )
```

### Pattern 5: Retry Queue for Failed Operations

**What:** Track failed file IDs for retry on next sync.
**When to use:** When processing errors occur during sync.

```python
# Source: User decision + standard retry patterns
from datetime import datetime
from sqlalchemy import String, Text, Integer, DateTime
from sqlalchemy.orm import Mapped, mapped_column

class RetryQueue(Base):
    """Track failed file operations for retry."""
    __tablename__ = "retry_queue"

    file_id: Mapped[str] = mapped_column(String(44), primary_key=True)
    operation: Mapped[str] = mapped_column(String(16))  # add, update, delete, reprocess
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    first_failed: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_failed: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    file_data_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # Cached file data
```

### Pattern 6: Progress Reporting with Rich

**What:** Visual progress bar for sync operations.
**When to use:** During sync when not in quiet mode.

```python
# Source: Typer/Rich documentation
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

def sync_with_progress(changes: list, processor) -> dict:
    """Process changes with visual progress bar.

    Returns:
        Stats dict with counts.
    """
    stats = {"updated": 0, "deleted": 0, "added": 0, "failed": 0}

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
    ) as progress:
        task = progress.add_task("Syncing changes...", total=len(changes))

        for change in changes:
            result = processor(change)
            stats[result.action.value] += 1
            progress.advance(task)

    return stats
```

### Pattern 7: Auto-Detect Sync Mode

**What:** Automatically choose full or incremental sync.
**When to use:** At CLI invocation of `gsift index`.

```python
# Source: User decision - single command, auto-detect
def should_do_incremental(
    sync_state: Optional[SyncState],
    force_full: bool,
    indexed_paths: list[str],
) -> bool:
    """Determine if incremental sync is possible.

    Returns:
        True for incremental, False for full re-index.
    """
    if force_full:
        return False

    if sync_state is None or sync_state.change_token is None:
        return False  # No token = must do full

    # Check if indexed paths changed (user decision: warn and require full)
    current_hash = hash_paths(indexed_paths)
    if sync_state.indexed_path_hash != current_hash:
        return False  # Paths changed = full re-index

    return True
```

### Pattern 8: Token Invalidation Handling

**What:** Handle 410 errors and invalid tokens gracefully.
**When to use:** When changes.list() returns an error.

```python
# Source: Google Calendar API pattern (applies to Drive), user decision
from googleapiclient.errors import HttpError

def sync_with_fallback(service, token: str, on_full_sync) -> str:
    """Attempt incremental sync with fallback to full.

    Per user decision:
    - Invalid/expired token: warn, fall back to full re-index automatically
    """
    try:
        for changes, new_token in list_changes(service, token):
            process_changes(changes)
            if new_token:
                return new_token
    except HttpError as e:
        if e.resp.status == 410:
            # Token expired/invalid - fall back to full sync
            logger.warning(
                "Change token expired or invalid. Performing full re-index."
            )
            on_full_sync()  # Trigger full crawl
            return get_start_page_token(service)
        raise

    return token  # Token unchanged if no changes
```

### Anti-Patterns to Avoid

- **Not storing the token atomically:** Save token only after all changes processed successfully.
- **Ignoring `removed` changes:** Always process deleted files to keep index clean.
- **Assuming file data always present:** `removed=true` changes may lack `file` data.
- **Processing changes for non-indexed paths:** Filter to configured paths only.
- **Updating token during dry-run:** Dry-run should not modify sync state.
- **Silent fallback to full sync:** Always warn when doing unexpected full re-index.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Change detection | Custom polling | changes.list() API | Handles all edge cases, efficient |
| Progress bars | Print statements | Rich Progress | Beautiful, handles terminal width |
| Retry persistence | In-memory list | SQLite RetryQueue | Survives crashes, queryable |
| Token expiration detection | Time-based | API 410 response | Server-authoritative |
| Batch processing | Manual chunking | Generator with pagination | Memory efficient |

**Key insight:** The Changes API is specifically designed for incremental sync - it handles all the complexity of detecting moves, renames, permission changes, and deletions. Don't try to compute diffs manually.

## Common Pitfalls

### Pitfall 1: Not Including Removed Items

**What goes wrong:** Deleted files remain in index, cluttering search results.
**Why it happens:** Forgetting `includeRemoved=true` in changes.list() call.
**How to avoid:** Always pass `includeRemoved=true` to get deletion events.
**Warning signs:** Index size grows but never shrinks; deleted files appear in search.

### Pitfall 2: Token Lost on Crash

**What goes wrong:** Full re-index required after any failure.
**Why it happens:** Storing token in memory or updating before processing completes.
**How to avoid:** Store token in SQLite only after all changes successfully processed.
**Warning signs:** Frequent full re-indexes after "interrupted" syncs.

### Pitfall 3: Not Handling 410 Errors

**What goes wrong:** Sync fails permanently with cryptic error.
**Why it happens:** Token can become invalid for various server-side reasons.
**How to avoid:** Catch 410 errors, warn user, and fall back to full re-index.
**Warning signs:** Error: "Invalid page token" or similar after working fine.

### Pitfall 4: Processing Non-Indexed Paths

**What goes wrong:** Files outside configured paths get added to index.
**Why it happens:** Changes API returns ALL changes for the account.
**How to avoid:** Filter changes to only files within configured index paths.
**Warning signs:** Index contains unexpected files; size larger than expected.

### Pitfall 5: Dry-Run Consumes Token

**What goes wrong:** Running dry-run advances the token, missing real changes.
**Why it happens:** Not separating dry-run logic from token update.
**How to avoid:** Never update stored token during `--dry-run` operations.
**Warning signs:** Changes disappear after dry-run; real run shows "no changes."

### Pitfall 6: API Quota Exhaustion Mid-Sync

**What goes wrong:** Sync fails partway through, leaves inconsistent state.
**Why it happens:** Rate limit hit without graceful handling.
**How to avoid:** Save progress incrementally; use retry queue for failed items.
**Warning signs:** 429 errors; partial updates; files stuck in pending state.

### Pitfall 7: Permission Changes Missed

**What goes wrong:** Search returns files user no longer has access to.
**Why it happens:** Only checking file content changes, not permission updates.
**How to avoid:** Always sync permissions for any changed file (per user decision).
**Warning signs:** Search shows files that return 403 when accessed.

## Code Examples

### Complete Changes API Request

```python
# Source: Google Drive API v3 Reference
CHANGE_FIELDS = (
    "nextPageToken,newStartPageToken,"
    "changes(fileId,removed,time,changeType,"
    "file(id,name,mimeType,parents,size,createdTime,modifiedTime,"
    "webViewLink,md5Checksum,driveId,trashed,"
    "permissions(id,type,role,emailAddress,domain,displayName,"
    "expirationTime,deleted,"
    "permissionDetails(permissionType,role,inherited,inheritedFrom))))"
)

def fetch_changes(service, token: str) -> dict:
    """Fetch a page of changes with all required fields."""
    return service.changes().list(
        pageToken=token,
        includeRemoved=True,
        includeItemsFromAllDrives=True,
        supportsAllDrives=True,
        fields=CHANGE_FIELDS,
        pageSize=100,
    ).execute()
```

### Sync Stats Output

```python
# Source: User decisions for output modes
from dataclasses import dataclass
from typing import Optional
import json

@dataclass
class SyncStats:
    """Statistics from a sync run."""
    updated: int = 0
    deleted: int = 0
    added: int = 0
    failed: int = 0
    duration_seconds: float = 0.0
    is_incremental: bool = True

    def format_default(self) -> str:
        """Default summary format: '12 updated, 3 deleted, 5 new'"""
        parts = []
        if self.updated > 0:
            parts.append(f"{self.updated} updated")
        if self.deleted > 0:
            parts.append(f"{self.deleted} deleted")
        if self.added > 0:
            parts.append(f"{self.added} new")
        if not parts:
            return "No changes"
        return ", ".join(parts)

    def format_json(self) -> str:
        """JSON format for --json flag."""
        return json.dumps({
            "status": "success" if self.failed == 0 else "partial",
            "mode": "incremental" if self.is_incremental else "full",
            "updated": self.updated,
            "deleted": self.deleted,
            "added": self.added,
            "failed": self.failed,
            "duration_seconds": self.duration_seconds,
        })
```

### CLI Index Command Enhancement

```python
# Source: User decisions - auto-detect mode
@app.command()
def index(
    ctx: typer.Context,
    full: bool = typer.Option(
        False, "--full", help="Force full re-index, discarding existing token"
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Preview changes without modifying index"
    ),
    resume: bool = typer.Option(
        False, "--resume", help="Resume interrupted crawl (full index only)"
    ),
    quiet: bool = typer.Option(
        False, "--quiet", "-q", help="No output, just exit code"
    ),
) -> None:
    """Crawl configured Drive paths and update index.

    Automatically uses incremental sync if a change token exists.
    Use --full to force a complete re-index.
    """
    # ... implementation ...
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Full re-crawl every run | Changes API incremental | Drive API v3 (2015) | 10-100x faster for large indexes |
| teamDriveId parameter | driveId parameter | 2020 | Unified naming for shared drives |
| Polling-only detection | Push notifications available | Drive API v3 | Optional real-time via changes.watch() |

**Deprecated/outdated:**
- `teamDriveId`: Use `driveId` instead
- `supportsTeamDrives`: Use `supportsAllDrives` instead
- Token expiration: Page tokens "don't expire" per official docs (but can be invalidated)

## Open Questions

1. **Shared Drive Scoped Tokens**
   - What we know: `driveId` parameter scopes token to specific shared drive
   - What's unclear: Whether to use one token per drive or global token
   - Recommendation: Start with global token; implement per-drive if needed

2. **Optimal Batch Size for Processing**
   - What we know: pageSize 100 is safe default for API calls
   - What's unclear: Best batch size for SQLite upserts during change processing
   - Recommendation: Process in batches of 50-100, commit after each batch

3. **Path Change Detection Hash Algorithm**
   - What we know: Need to detect when configured paths change
   - What's unclear: Best hashing approach for path list
   - Recommendation: Sort paths, join with delimiter, SHA256 hash

4. **Retry Queue Expiration**
   - What we know: Failed items should retry on next sync
   - What's unclear: When to give up on permanently failed items
   - Recommendation: Mark as permanent failure after 5 retries, log warning

## Sources

### Primary (HIGH confidence)
- [Google Drive Changes API Reference - changes.list](https://developers.google.com/workspace/drive/api/reference/rest/v3/changes/list) - Complete API specification
- [Google Drive Changes API Reference - getStartPageToken](https://developers.google.com/workspace/drive/api/reference/rest/v3/changes/getStartPageToken) - Token retrieval
- [Google Drive Retrieve Changes Guide](https://developers.google.com/workspace/drive/api/guides/manage-changes) - Official implementation guide
- [Google Drive Error Handling](https://developers.google.com/workspace/drive/api/guides/handle-errors) - Error codes and recovery
- [Typer Progress Bar Tutorial](https://typer.tiangolo.com/tutorial/progressbar/) - CLI progress patterns
- [Rich Progress Documentation](https://rich.readthedocs.io/en/latest/progress.html) - Advanced progress bars

### Secondary (MEDIUM confidence)
- [Google Calendar Sync Guide](https://developers.google.com/workspace/calendar/api/guides/sync) - Similar pattern for 410 handling
- [tqdm vs Rich Comparison](https://medium.com/pythoneers/from-tqdm-to-rich-my-quest-for-better-progress-bars-afff39985ffc) - Performance tradeoffs

### Tertiary (LOW confidence)
- Community patterns for incremental sync implementations

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - All libraries already in project, well-documented APIs
- Architecture: HIGH - Patterns from official Google documentation
- Pitfalls: HIGH - Based on API documentation and known error patterns
- Progress/output: MEDIUM - Rich is Typer dependency but specific patterns need validation

**Research date:** 2026-02-03
**Valid until:** 2026-03-03 (30 days - Google APIs are stable)

---

## Claude's Discretion Recommendations

Based on research, here are recommendations for areas marked as Claude's discretion:

### Progress Bar Implementation

**Recommendation:** Use Rich progress via Typer integration.

Rich is already a Typer dependency and provides beautiful, highly customizable progress bars. The slight performance overhead (5x slower than tqdm) is negligible for API-bound operations like Drive sync.

```python
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

with Progress(
    SpinnerColumn(),
    TextColumn("[progress.description]{task.description}"),
    BarColumn(),
    TaskProgressColumn(),
) as progress:
    task = progress.add_task("Syncing...", total=len(changes))
    for change in changes:
        process(change)
        progress.advance(task)
```

### Retry Queue Table Schema

**Recommendation:** Simple table with file_id as primary key.

```python
class RetryQueue(Base):
    __tablename__ = "retry_queue"

    file_id: Mapped[str] = mapped_column(String(44), primary_key=True)
    operation: Mapped[str] = mapped_column(String(16))  # add, update, delete, reprocess
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    first_failed: Mapped[datetime] = mapped_column(DateTime)
    last_failed: Mapped[datetime] = mapped_column(DateTime)
    file_data_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
```

Key design choices:
- `file_id` as primary key (one retry entry per file)
- `file_data_json` caches the file metadata for retry without re-fetching
- `retry_count` enables exponential backoff or permanent failure marking
- Store in same database as metadata.db for atomic operations

### Batching Strategy for Large Change Sets

**Recommendation:** Process in batches of 50 changes with intermediate commits.

```python
BATCH_SIZE = 50

def process_changes_batched(changes: list, metadata_store, vector_store):
    """Process changes in batches with intermediate commits."""
    for i in range(0, len(changes), BATCH_SIZE):
        batch = changes[i:i + BATCH_SIZE]

        for change in batch:
            process_single_change(change, metadata_store, vector_store)

        # Commit after each batch for crash recovery
        metadata_store.commit()

    # Final commit
    metadata_store.commit()
```

Rationale:
- 50 is small enough for quick recovery if interrupted
- Large enough to amortize commit overhead
- Matches typical API page size for natural boundaries

### Warning Message Formatting

**Recommendation:** Clear, actionable warnings with consistent prefix.

```python
# Token expiration
typer.echo(
    "Warning: Change token expired. Performing full re-index.",
    err=True,
)

# No token exists
typer.echo(
    "Note: No sync token found. Performing initial full index.",
    err=True,
)

# Path configuration changed
typer.echo(
    "Warning: Index paths changed since last sync. Performing full re-index.",
    err=True,
)

# API quota exceeded
typer.echo(
    "Warning: API quota exceeded. Progress saved. Run again to continue.",
    err=True,
)
```

Formatting guidelines:
- Use `err=True` for warnings (stderr)
- Start with "Warning:" or "Note:" prefix
- Include actionable information
- Keep under 80 characters when possible
