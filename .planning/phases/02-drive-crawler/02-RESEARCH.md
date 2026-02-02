# Phase 2: Drive Crawler - Research

**Researched:** 2026-02-02
**Domain:** Google Drive API, service account authentication, recursive crawling, rate limiting
**Confidence:** HIGH

## Summary

This research covers the technical foundations for implementing the Drive crawler: authenticating with Google Drive API via service account, recursively crawling folder structures, capturing file metadata and permissions, handling API rate limits, and implementing checkpoint/resume functionality.

The standard approach uses:
- **google-api-python-client** (v2.188.0) for Drive API access via `discovery.build()`
- **google-auth** for service account authentication via `Credentials.from_service_account_file()`
- **tenacity** for exponential backoff retry on rate limit errors (429) and transient failures
- Pagination via `nextPageToken` with batch requests using `pageSize=100-1000`
- SQLite checkpoint table for tracking crawl progress and enabling resume
- YAML config for specifying Drive paths (folder IDs and URLs)

**Primary recommendation:** Use google-api-python-client with tenacity retry wrapper for all API calls. Store crawl state (pending folders, completed files) in SQLite checkpoint table. Parse Drive URLs to extract folder IDs using regex. Implement breadth-first crawl to capture folder structure before diving deep.

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| google-api-python-client | 2.188.0 | Drive API client | Official Google library, caches discovery docs locally |
| google-auth | latest | Service account auth | `Credentials.from_service_account_file()` standard pattern |
| tenacity | 8.x | Retry with backoff | Production-grade exponential backoff, decorators, async support |
| PyYAML | >=6.0 | Config parsing | Already in project from Phase 1 |
| Pydantic | >=2.10.0 | Config validation | Already in project from Phase 1 |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| google-auth-httplib2 | latest | HTTP transport | Required by google-api-python-client |
| httplib2 | latest | HTTP client | Dependency of google-api-python-client |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| tenacity | Built-in num_retries | tenacity provides more control, logging hooks, async support |
| SQLite checkpoint | JSON file | SQLite already in project, supports concurrent access, atomic updates |
| Breadth-first crawl | Depth-first | BFS better for checkpointing (complete folders), DFS uses less memory |

**Installation:**
```bash
pip install \
    google-api-python-client>=2.180.0 \
    google-auth>=2.0.0 \
    google-auth-httplib2>=0.1.0 \
    tenacity>=8.0.0
```

## Architecture Patterns

### Recommended Project Structure

```
src/gsift/
├── core/
│   ├── config.py         # Existing - add IndexConfig for paths
│   └── drive.py          # NEW: Drive API wrapper with auth
├── crawler/              # NEW: Crawl orchestration
│   ├── __init__.py
│   ├── indexer.py        # Main crawl orchestration
│   └── checkpoint.py     # Checkpoint state management
├── storage/
│   ├── models.py         # Existing - add CrawlCheckpoint model
│   └── metadata.py       # Existing - add permission/checkpoint methods
└── cli/
    └── main.py           # Add `index` command
```

### Pattern 1: Service Account Authentication

**What:** Authenticate with Drive API using service account JSON credentials.
**When to use:** For all indexing operations (service-to-service auth).

```python
# Source: Google Drive API Python Quickstart
from google.oauth2 import service_account
from googleapiclient.discovery import build

SCOPES = ['https://www.googleapis.com/auth/drive.readonly']

def create_drive_service(service_account_path: str):
    """Create authenticated Drive API service."""
    credentials = service_account.Credentials.from_service_account_file(
        service_account_path,
        scopes=SCOPES
    )
    return build('drive', 'v3', credentials=credentials)
```

### Pattern 2: Rate-Limited API Calls with Tenacity

**What:** Wrap Drive API calls with exponential backoff for rate limits.
**When to use:** For all files.list() and permissions.list() calls.

```python
# Source: Tenacity documentation + Google rate limit guidance
from tenacity import (
    retry,
    stop_after_attempt,
    wait_random_exponential,
    retry_if_exception_type,
    before_sleep_log,
)
from googleapiclient.errors import HttpError
import logging

logger = logging.getLogger(__name__)

def is_retryable_error(exception: BaseException) -> bool:
    """Check if error should trigger retry."""
    if isinstance(exception, HttpError):
        # 429 Too Many Requests - always retry
        # 403 with specific reasons - retry (rate limit vs permission denied)
        # 5xx - server errors, retry
        return exception.resp.status in (429, 500, 502, 503, 504) or (
            exception.resp.status == 403 and
            b'userRateLimitExceeded' in exception.content
        )
    return False

@retry(
    retry=retry_if_exception_type(HttpError),
    wait=wait_random_exponential(multiplier=1, min=1, max=60),
    stop=stop_after_attempt(6),
    before_sleep=before_sleep_log(logger, logging.WARNING),
    reraise=True,
)
def list_files_with_retry(service, **kwargs):
    """List files with automatic retry on rate limits."""
    return service.files().list(**kwargs).execute()
```

### Pattern 3: Paginated File Listing

**What:** Iterate through all files using nextPageToken pagination.
**When to use:** For listing files in folders (always paginate, don't assume small results).

```python
# Source: Google Drive API files.list documentation
def list_all_files_in_folder(service, folder_id: str, fields: str):
    """List all files in a folder with pagination."""
    all_files = []
    page_token = None

    while True:
        results = list_files_with_retry(
            service,
            q=f"'{folder_id}' in parents and trashed=false",
            pageSize=100,  # Max 1000, 100 is safe default
            fields=f"nextPageToken, files({fields})",
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
            pageToken=page_token,
        )

        files = results.get('files', [])
        all_files.extend(files)

        page_token = results.get('nextPageToken')
        if not page_token:
            break

    return all_files
```

### Pattern 4: Shared Drive Support

**What:** Query parameters required for shared drive access.
**When to use:** Always include these parameters to support both My Drive and Shared Drives.

```python
# Source: Google Drive shared drive implementation guide
def list_files_with_shared_drive_support(service, folder_id: str, fields: str):
    """List files with shared drive support."""
    return service.files().list(
        q=f"'{folder_id}' in parents and trashed=false",
        supportsAllDrives=True,           # Required for shared drives
        includeItemsFromAllDrives=True,   # Include both My Drive and shared
        # For searching within a specific shared drive:
        # corpora='drive',
        # driveId='SHARED_DRIVE_ID',
        fields=f"nextPageToken, files({fields})",
    ).execute()
```

### Pattern 5: Permission Fetching with Inherited Flag

**What:** Fetch permissions for a file, capturing inheritance information.
**When to use:** For every file to enable permission-based search filtering.

```python
# Source: Google Drive permissions.list documentation
PERMISSION_FIELDS = (
    "permissions(id, type, role, emailAddress, domain, "
    "displayName, expirationTime, deleted, "
    "permissionDetails(permissionType, role, inherited, inheritedFrom))"
)

def get_file_permissions(service, file_id: str):
    """Get permissions for a file including inheritance info."""
    return service.permissions().list(
        fileId=file_id,
        supportsAllDrives=True,
        fields=PERMISSION_FIELDS,
    ).execute()
```

### Pattern 6: Drive URL to Folder ID Extraction

**What:** Parse Google Drive URLs to extract folder/file IDs.
**When to use:** When config specifies URLs instead of raw IDs.

```python
# Source: Community regex patterns for Drive URLs
import re
from typing import Optional

DRIVE_ID_PATTERN = re.compile(
    r'(?:folders/|file/d/|open\?id=|id=)([-\w]{25,})'
)

def extract_drive_id(url_or_id: str) -> Optional[str]:
    """Extract Drive ID from URL or return ID if already bare."""
    # If it looks like a bare ID (25+ chars, alphanumeric + hyphens)
    if re.match(r'^[-\w]{25,}$', url_or_id):
        return url_or_id

    # Try to extract from URL
    match = DRIVE_ID_PATTERN.search(url_or_id)
    return match.group(1) if match else None
```

### Pattern 7: Checkpoint Table for Resume

**What:** Store crawl state in SQLite for interrupt/resume capability.
**When to use:** Enable `--resume` flag to continue interrupted crawls.

```python
# Source: Durable execution patterns with SQLite
from sqlalchemy import String, DateTime, Enum
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime
import enum

class CrawlState(enum.Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"

class CrawlCheckpoint(Base):
    """Track crawl progress for resume capability."""
    __tablename__ = "crawl_checkpoints"

    # Unique identifier for this crawl session
    crawl_id: Mapped[str] = mapped_column(String(36), primary_key=True)

    # Folder being crawled
    folder_id: Mapped[str] = mapped_column(String(44), primary_key=True)

    # Current state
    state: Mapped[str] = mapped_column(String(16), default="pending")

    # Pagination token for resume within folder
    page_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Progress tracking
    files_processed: Mapped[int] = mapped_column(default=0)
    started_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)

    # Error tracking
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(default=0)
```

### Pattern 8: Breadth-First Crawl with Queue

**What:** Use BFS to process folders level by level.
**When to use:** For unlimited depth crawls with checkpoint support.

```python
# Source: Standard BFS crawl pattern
from collections import deque
from dataclasses import dataclass
from typing import List

@dataclass
class FolderTask:
    folder_id: str
    path: str  # "/root/subfolder/..."
    depth: int

def crawl_breadth_first(service, root_ids: List[str], checkpoint_store):
    """Crawl Drive folders using BFS for better checkpoint granularity."""
    queue = deque()

    # Initialize queue with root folders
    for folder_id in root_ids:
        queue.append(FolderTask(folder_id, "/", depth=0))

    while queue:
        task = queue.popleft()

        # Check if already processed (resume case)
        if checkpoint_store.is_completed(task.folder_id):
            continue

        # Mark as in-progress
        checkpoint_store.mark_in_progress(task.folder_id)

        try:
            # List all items in folder
            items = list_all_files_in_folder(service, task.folder_id, FILE_FIELDS)

            for item in items:
                # Store metadata
                store_file_metadata(item, task.path)

                # Queue subfolders for processing
                if item['mimeType'] == 'application/vnd.google-apps.folder':
                    child_path = f"{task.path}{item['name']}/"
                    queue.append(FolderTask(item['id'], child_path, task.depth + 1))

            # Mark as completed
            checkpoint_store.mark_completed(task.folder_id)

        except Exception as e:
            checkpoint_store.mark_failed(task.folder_id, str(e))
            raise
```

### Pattern 9: Index Configuration in YAML

**What:** Configuration schema for specifying Drive paths to index.
**When to use:** Config-only path specification (per user decision).

```python
# Source: Pydantic YAML validation patterns
from pydantic import BaseModel, Field, field_validator
from typing import List, Optional

class IndexPathConfig(BaseModel):
    """Configuration for a single path to index."""
    path: str = Field(..., description="Folder ID or Drive URL")
    label: Optional[str] = Field(None, description="Human-readable label")

class IndexConfig(BaseModel):
    """Configuration for the index command."""
    paths: List[IndexPathConfig] = Field(
        default_factory=list,
        description="Drive paths to crawl",
    )

    @field_validator('paths', mode='before')
    @classmethod
    def parse_paths(cls, v):
        """Accept both string list and object list."""
        if not v:
            return []
        result = []
        for item in v:
            if isinstance(item, str):
                result.append(IndexPathConfig(path=item))
            elif isinstance(item, dict):
                result.append(IndexPathConfig(**item))
            else:
                result.append(item)
        return result
```

**Example config.yaml:**
```yaml
profiles:
  default:
    service_account: /path/to/service-account.json
    index:
      paths:
        - path: "1ABC123XYZ..."  # Bare folder ID
          label: "Engineering Docs"
        - path: "https://drive.google.com/drive/folders/2DEF456..."
          label: "HR Documents"
```

### Anti-Patterns to Avoid

- **Ignoring rate limits:** Always use tenacity retry wrapper, never raw API calls.
- **Not using supportsAllDrives:** Will miss shared drive content silently.
- **Hardcoded pageSize:** Use 100 as default, allow tuning via config.
- **Fetching all fields:** Use specific `fields` parameter to reduce response size.
- **DFS without checkpointing:** BFS allows folder-level checkpoints; DFS can lose progress.
- **Storing permissions separately from files:** Store in same transaction for consistency.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Exponential backoff | Custom sleep loops | tenacity | Handles edge cases, async, logging, jitter |
| Drive URL parsing | Custom string splits | Regex pattern | Handles all URL formats (folder, file, open, view) |
| API client creation | Manual HTTP | google-api-python-client | Handles auth, discovery, request formatting |
| Pagination | Manual token tracking | Iterator pattern with while loop | Standard pattern, well-tested |
| Service account auth | Custom JWT | google-auth library | Security-critical, handles refresh |

**Key insight:** Google APIs have many edge cases (rate limits, shared drives, pagination). Use official libraries and established patterns to avoid subtle bugs.

## Common Pitfalls

### Pitfall 1: Silent Shared Drive Exclusion

**What goes wrong:** Files in shared drives don't appear in results.
**Why it happens:** Missing `supportsAllDrives=True` and `includeItemsFromAllDrives=True`.
**How to avoid:** Always include both parameters in files.list() calls.
**Warning signs:** Users report missing folders they can see in Drive UI.

### Pitfall 2: Rate Limit Cascade Failure

**What goes wrong:** Hitting rate limits causes entire crawl to fail.
**Why it happens:** No retry logic, or retrying too aggressively.
**How to avoid:** Use exponential backoff with jitter (tenacity's `wait_random_exponential`).
**Warning signs:** 429 errors, or 403 with "userRateLimitExceeded" reason.

### Pitfall 3: Permission Fetch Explosion

**What goes wrong:** Crawl takes hours due to per-file permission API calls.
**Why it happens:** Calling permissions.list() for every file individually.
**How to avoid:** Request permissions in files.list() `fields` parameter when possible: `fields="files(id,name,permissions(...))"`.
**Warning signs:** Crawl time increases linearly with file count.

### Pitfall 4: Incomplete Field Specification

**What goes wrong:** Missing metadata fields cause downstream failures.
**Why it happens:** `fields` parameter doesn't include all needed fields.
**How to avoid:** Define FILE_FIELDS constant with all required fields, test with actual API.
**Warning signs:** KeyError when accessing file metadata.

### Pitfall 5: Lost Progress on Interrupt

**What goes wrong:** Ctrl+C loses all crawl progress, must restart from beginning.
**Why it happens:** No checkpoint persistence, or checkpoints only at crawl end.
**How to avoid:** Checkpoint after each folder completes, use BFS for folder-level granularity.
**Warning signs:** Long crawls must be restarted from scratch after any interruption.

### Pitfall 6: Service Account Access Confusion

**What goes wrong:** Service account can't access expected folders.
**Why it happens:** Service account isn't shared on the folders.
**How to avoid:** Share folders with service account email (from credentials JSON).
**Warning signs:** Empty file lists or 404 errors on folder IDs that exist.

### Pitfall 7: Inherited Permissions Not Captured

**What goes wrong:** Search filtering misses files user has access to via parent folder.
**Why it happens:** Only capturing direct permissions, not `permissionDetails[].inherited`.
**How to avoid:** Always include permissionDetails in permission fields, store inherited flag.
**Warning signs:** Users can access file in Drive but search says they can't.

## Code Examples

### Complete File Metadata Fields

```python
# Source: Google Drive API File resource documentation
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
    "driveId",  # For shared drive detection
    "permissions(id,type,role,emailAddress,domain,displayName,"
    "expirationTime,deleted,permissionDetails(permissionType,role,inherited,inheritedFrom))",
])
```

### Permission Storage Model Update

```python
# Extension to existing Permission model
class Permission(Base):
    __tablename__ = "permissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    file_id: Mapped[str] = mapped_column(
        ForeignKey("files.file_id", ondelete="CASCADE")
    )
    permission_id: Mapped[str] = mapped_column(String(44))
    type: Mapped[str] = mapped_column(String(16))  # user, group, domain, anyone
    role: Mapped[str] = mapped_column(String(16))  # owner, writer, reader, commenter
    email_address: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    domain: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # NEW: Inheritance tracking (per user decision)
    inherited: Mapped[bool] = mapped_column(default=False)
    inherited_from: Mapped[Optional[str]] = mapped_column(String(44), nullable=True)

    # NEW: Expiration for time-limited shares
    expiration_time: Mapped[Optional[datetime]] = mapped_column(nullable=True)

    # NEW: Deleted flag for removed accounts
    deleted: Mapped[bool] = mapped_column(default=False)

    file: Mapped["File"] = relationship(back_populates="permissions")
```

### CLI Index Command

```python
# Source: Typer CLI patterns from Phase 1
import typer
from typing import Optional

app = typer.Typer()

@app.command()
def index(
    resume: bool = typer.Option(False, "--resume", help="Resume interrupted crawl"),
    verbose: bool = typer.Option(False, "-v", "--verbose", help="Show progress"),
    profile: Optional[str] = typer.Option(None, "--profile", "-p", help="Profile name"),
):
    """Crawl Drive paths and index metadata."""
    from gsift.crawler.indexer import run_crawl
    from gsift.core.config import load_config, ensure_data_dir

    config = load_config()
    profile_name = profile or config.default_profile
    data_dir = ensure_data_dir(profile_name)

    try:
        stats = run_crawl(
            config=config,
            profile=profile_name,
            data_dir=data_dir,
            resume=resume,
            verbose=verbose,
        )
        if verbose:
            typer.echo(f"Crawl complete: {stats.files_indexed} files, {stats.folders_processed} folders")
        raise typer.Exit(code=0)
    except Exception as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=1)
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Dynamic discovery document fetch | Cached discovery in library | google-api-python-client 2.0 (2021) | Faster startup, offline capable |
| teamDriveId parameter | driveId parameter | Drive API v3 (2020) | Unified naming for shared drives |
| teamDrivePermissionDetails | permissionDetails | Drive API (2023) | Works for both My Drive and shared |
| Manual backoff loops | tenacity library | N/A | Cleaner code, battle-tested |

**Deprecated/outdated:**
- `teamDriveId`: Use `driveId` instead
- `teamDrivePermissionDetails`: Use `permissionDetails` instead
- `corpus` parameter: Use `corpora` (plural) instead
- Dynamic discovery: v2+ uses cached discovery documents

## Open Questions

1. **Batch API for Permissions**
   - What we know: Permissions can be included in files.list() fields
   - What's unclear: Performance difference between inline vs. separate calls
   - Recommendation: Try inline first (`fields="files(id,permissions(...))")`, benchmark

2. **Optimal Page Size**
   - What we know: Valid range is 1-1000, default is 100
   - What's unclear: Best value for this use case
   - Recommendation: Start with 100, allow config override, monitor rate limits

3. **Crawl Session ID Generation**
   - What we know: Need unique ID for checkpoint tracking
   - What's unclear: UUID vs timestamp-based
   - Recommendation: Use UUID4 for uniqueness, store in checkpoint table

4. **Progress Reporting in Verbose Mode**
   - What we know: -v flag enables progress output
   - What's unclear: Frequency of updates (per file, per folder, per page?)
   - Recommendation: Per folder for BFS, with file count summary

## Sources

### Primary (HIGH confidence)
- [Google Drive API files.list](https://developers.google.com/drive/api/reference/rest/v3/files/list) - Pagination, fields, query parameters
- [Google Drive API permissions](https://developers.google.com/workspace/drive/api/reference/rest/v3/permissions) - Permission resource schema
- [Google Drive API Usage Limits](https://developers.google.com/drive/api/guides/limits) - Rate limits, quotas
- [Implement shared drive support](https://developers.google.com/workspace/drive/api/guides/enable-shareddrives) - supportsAllDrives, corpora
- [Tenacity Documentation](https://tenacity.readthedocs.io/) - Retry patterns, exponential backoff
- [google-api-python-client](https://github.com/googleapis/google-api-python-client) - v2.188.0, discovery.build()

### Secondary (MEDIUM confidence)
- [Google Drive API Python Quickstart](https://developers.google.com/drive/api/quickstart/python) - Service account auth patterns
- [Simon Willison's TIL: Recursive Drive fetch](https://til.simonwillison.net/googlecloud/recursive-fetch-google-drive) - Real-world pagination example
- [Drive URL Regex patterns](https://github.com/dandyraka/GDriveRegex) - ID extraction patterns

### Tertiary (LOW confidence)
- [Durable Execution with SQLite](https://www.morling.dev/blog/building-durable-execution-engine-with-sqlite/) - Checkpoint pattern inspiration

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - All libraries verified via official docs, PyPI, GitHub
- Architecture: HIGH - Patterns from official Google documentation
- Pitfalls: HIGH - Based on API documentation and community experience
- Checkpoint design: MEDIUM - Inspired by durable execution patterns, adapted for this use case

**Research date:** 2026-02-02
**Valid until:** 2026-03-02 (30 days - Google APIs are stable)

---

## Claude's Discretion Recommendations

Based on research, here are recommendations for areas marked as Claude's discretion:

### Checkpoint Table Schema Design
**Recommendation:** Use the `CrawlCheckpoint` model shown in Pattern 7. Key fields:
- `crawl_id` + `folder_id` composite primary key
- `state` enum (pending, in_progress, completed, failed)
- `page_token` for resume within paginated results
- `files_processed` counter for progress reporting

### Retry/Backoff Strategy
**Recommendation:** Use tenacity with these parameters:
- `wait_random_exponential(multiplier=1, min=1, max=60)` - jitter prevents thundering herd
- `stop_after_attempt(6)` - ~2 minutes max retry time per call
- Retry on: 429, 5xx, and 403 with "userRateLimitExceeded"
- Log before sleep for observability

### Page Token Handling
**Recommendation:**
- Store `nextPageToken` in checkpoint when folder processing is interrupted
- On resume, load token and continue from where left off
- Clear token when folder completes
- Use `pageSize=100` as default (safe, tunable)

### Crawl Ordering
**Recommendation:** Breadth-first (BFS) because:
- Natural checkpoint boundaries (per folder)
- Captures folder structure early
- Better progress estimation
- Queue-based implementation is simpler to checkpoint
