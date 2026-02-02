# Phase 6: CLI & Output - Research

**Researched:** 2026-02-02
**Domain:** CLI completion, JSON output formatting, health checks
**Confidence:** HIGH

## Summary

Phase 6 enhances the existing gsift CLI with missing commands (`status`, `doctor`) and agent-friendly JSON output. The core CLI commands (`index`, `process`, `search`, `auth`) already exist from Phase 5. This phase focuses on polish: metadata envelopes for JSON, pagination support, and diagnostic commands.

The existing Typer-based CLI in `src/gsift/cli/main.py` provides a solid foundation. The `--json` flag infrastructure already exists but needs enhancement for agent consumption. The key additions are the agent-friendly response envelope with `total_count`/`returned_count`/`offset`, and new commands that report system health and index statistics.

**Primary recommendation:** Enhance existing JSON output with metadata envelopes; add `status` command using SQLAlchemy queries; add `doctor` command with sequential health checks returning structured results.

## Standard Stack

The existing stack is already in place. No new dependencies needed.

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| typer | >=0.21.0 | CLI framework | Already used; rich help, type-safe arguments |
| sqlalchemy | >=2.0.40 | Database ORM | Already used for metadata queries |
| chromadb | >=1.4.0 | Vector store | Already used; `collection.count()` for stats |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| json (stdlib) | - | JSON serialization | Already in use for `--json` output |
| datetime (stdlib) | - | Timestamp formatting | For status timestamps |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Plain json | pydantic.json_schema | Overkill for simple output; adds dep |
| Manual pagination | sqlalchemy pagination | Already doing manual offset/limit; consistent |

**Installation:**
No new packages needed. Existing dependencies sufficient.

## Architecture Patterns

### Existing Structure
```
src/gsift/
├── cli/
│   ├── __init__.py
│   ├── main.py          # CLI entry point - MODIFY
│   └── errors.py        # Error formatting - MODIFY (add envelope helper)
├── storage/
│   ├── metadata.py      # SQLiteMetadataStore - ADD status queries
│   └── vectors.py       # ChromaVectorStore - already has count()
└── core/
    └── config.py        # Config loading - used by doctor
```

### Pattern 1: Agent-Friendly JSON Envelope
**What:** Wrap all JSON responses in a consistent envelope with operational metadata.
**When to use:** All `--json` output for commands that return data.
**Example:**
```python
# Source: CONTEXT.md decision + gh CLI patterns
def format_json_envelope(
    results: list,
    status: str = "success",
    query: str | None = None,
    total_count: int | None = None,
    offset: int = 0,
) -> dict:
    """Create agent-friendly JSON envelope."""
    envelope = {
        "status": status,
        "returned_count": len(results),
        "results": results,
    }
    if query is not None:
        envelope["query"] = query
    if total_count is not None:
        envelope["total_count"] = total_count
        envelope["offset"] = offset
    return envelope
```

### Pattern 2: Health Check as Sequential Checks
**What:** Doctor command runs checks in sequence, collecting pass/fail for each.
**When to use:** Diagnostics and system validation.
**Example:**
```python
# Source: wp-cli doctor-command patterns
@dataclass
class CheckResult:
    name: str
    status: str  # "success", "warning", "error"
    message: str
    details: dict | None = None

def run_checks(profile_config) -> list[CheckResult]:
    checks = []
    # Config file
    checks.append(check_config())
    # Service account
    checks.append(check_service_account(profile_config))
    # Drive connectivity
    if checks[-1].status == "success":
        checks.append(check_drive_connectivity(profile_config))
    # OAuth tokens
    checks.append(check_oauth_tokens(profile_config))
    # Database integrity
    checks.append(check_database(profile_config))
    # Vector store
    checks.append(check_vector_store(profile_config))
    return checks
```

### Pattern 3: Status Query Aggregation
**What:** Single database query with aggregation for status counts.
**When to use:** Status command showing index statistics.
**Example:**
```python
# SQLAlchemy aggregation pattern
from sqlalchemy import func, case

def get_index_stats(session: Session) -> dict:
    """Get aggregated index statistics."""
    stats = session.query(
        func.count(File.file_id).label("total_files"),
        func.count(
            case((ProcessingStatus.extraction_status == "completed", 1))
        ).label("extracted"),
        func.count(
            case((ProcessingStatus.summary_status == "completed", 1))
        ).label("summarized"),
        func.count(
            case((ProcessingStatus.embedding_status == "completed", 1))
        ).label("embedded"),
        func.count(
            case((ProcessingStatus.extraction_status == "failed", 1))
        ).label("failed"),
        func.max(File.indexed_at).label("last_indexed"),
    ).outerjoin(ProcessingStatus).first()
    return dict(stats._mapping)
```

### Anti-Patterns to Avoid
- **Mixed output formats:** Never mix human text with JSON. If `--json`, output ONLY valid JSON.
- **Forgetting total_count:** Agents need to know if pagination continues. Always include.
- **Catching exceptions silently in doctor:** Each check should report its own status, not crash the whole command.
- **Hardcoded pagination defaults:** Use constants that can be referenced and tested.

## Don't Hand-Roll

Problems that look simple but have existing solutions:

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| JSON serialization | Custom string building | json.dumps() with indent | Handles escaping, unicode |
| Exit codes | Ad-hoc numbers | Consistent 0/1/2 pattern | gh CLI convention is clear |
| Date formatting | Manual strftime | datetime.isoformat() | ISO8601 is agent-friendly |

**Key insight:** The existing CLI already has good patterns. This phase is enhancement, not replacement.

## Common Pitfalls

### Pitfall 1: total_count Without Counting
**What goes wrong:** Returning `total_count: len(results)` which equals `returned_count`. Useless for pagination.
**Why it happens:** ChromaDB doesn't return total count from query; lazy implementation.
**How to avoid:** For status, query database count directly. For search, ChromaDB requires separate `collection.count()` or estimating via large fetch.
**Warning signs:** `total_count == returned_count` in all responses.

### Pitfall 2: Doctor Command That Can't Run When Broken
**What goes wrong:** Doctor fails to import because a dependency is missing.
**Why it happens:** Heavy imports at module level.
**How to avoid:** Lazy imports inside each check function. Doctor should run even when config is broken.
**Warning signs:** Doctor crashes before printing any check results.

### Pitfall 3: Human Output Polluting JSON
**What goes wrong:** Progress messages ("Processing...") get mixed into JSON output.
**Why it happens:** Using typer.echo() for status when `--json` is set.
**How to avoid:** Check json_output flag before any echo. Use stderr for progress when needed.
**Warning signs:** Invalid JSON parse errors in agent logs.

### Pitfall 4: Pagination Without Offset Echo
**What goes wrong:** Agent paginates but response doesn't confirm which page was returned.
**Why it happens:** Only returning results without echoing the offset used.
**How to avoid:** Always include `offset` in response envelope, even if 0.
**Warning signs:** Agent cannot verify pagination state from response alone.

### Pitfall 5: Inconsistent Status Fields
**What goes wrong:** `status` field means different things in different commands.
**Why it happens:** Ad-hoc addition of status to each command.
**How to avoid:** Define clear semantics: "success" (all good), "partial" (some errors), "error" (failed).
**Warning signs:** Same exit code 0 with different status values.

## Code Examples

Verified patterns from existing codebase and best practices:

### JSON Output Envelope Helper
```python
# Add to cli/errors.py or new cli/output.py
import json
from typing import Any

def format_response(
    results: list[dict],
    *,
    query: str | None = None,
    total_count: int | None = None,
    offset: int = 0,
    status: str = "success",
) -> str:
    """Format JSON response with agent-friendly envelope.

    Per CONTEXT.md decisions:
    - Echo back query for agent context
    - Include total_count for pagination
    - Include offset so agent knows position
    """
    envelope: dict[str, Any] = {
        "status": status,
        "returned_count": len(results),
        "results": results,
    }
    if query is not None:
        envelope["query"] = query
    if total_count is not None:
        envelope["total_count"] = total_count
        envelope["offset"] = offset
    return json.dumps(envelope, indent=2)
```

### Status Command Database Query
```python
# Add to storage/metadata.py
def get_status_stats(self) -> dict:
    """Get index statistics for status command."""
    from sqlalchemy import func, case

    with Session(self.engine) as session:
        # File counts
        file_count = session.query(func.count(File.file_id)).scalar() or 0

        # Processing status counts (using outerjoin for files without status)
        status_query = session.query(
            func.count(case((ProcessingStatus.extraction_status == "completed", 1))),
            func.count(case((ProcessingStatus.summary_status == "completed", 1))),
            func.count(case((ProcessingStatus.embedding_status == "completed", 1))),
            func.count(case(
                (ProcessingStatus.extraction_status == "failed", 1),
                (ProcessingStatus.summary_status == "failed", 1),
                (ProcessingStatus.embedding_status == "failed", 1),
            )),
        ).select_from(File).outerjoin(ProcessingStatus).first()

        # Timestamps
        last_indexed = session.query(func.max(File.indexed_at)).scalar()
        last_processed = session.query(
            func.max(ProcessingStatus.last_attempt)
        ).scalar()

        return {
            "files_indexed": file_count,
            "files_extracted": status_query[0] or 0,
            "files_summarized": status_query[1] or 0,
            "files_embedded": status_query[2] or 0,
            "files_failed": status_query[3] or 0,
            "last_crawl_time": last_indexed.isoformat() if last_indexed else None,
            "last_process_time": last_processed.isoformat() if last_processed else None,
        }
```

### Doctor Command Check Pattern
```python
# Add check functions for doctor command
from dataclasses import dataclass, field
from typing import Any

@dataclass
class HealthCheck:
    """Result of a single health check."""
    name: str
    status: str  # "pass", "warn", "fail"
    message: str
    details: dict[str, Any] = field(default_factory=dict)

def check_config_file() -> HealthCheck:
    """Check config file accessibility."""
    from gsift.core.config import get_config_file
    config_path = get_config_file()

    if not config_path.exists():
        return HealthCheck(
            name="config_file",
            status="warn",
            message=f"Config file not found: {config_path}",
            details={"path": str(config_path)},
        )

    try:
        from gsift.core import load_config
        load_config()
        return HealthCheck(
            name="config_file",
            status="pass",
            message="Config file valid",
            details={"path": str(config_path)},
        )
    except Exception as e:
        return HealthCheck(
            name="config_file",
            status="fail",
            message=f"Config file invalid: {e}",
            details={"path": str(config_path), "error": str(e)},
        )

def check_service_account(profile_config) -> HealthCheck:
    """Check service account file accessibility."""
    if not profile_config.service_account:
        return HealthCheck(
            name="service_account",
            status="warn",
            message="No service account configured",
        )

    from pathlib import Path
    sa_path = Path(profile_config.service_account)

    if not sa_path.exists():
        return HealthCheck(
            name="service_account",
            status="fail",
            message=f"Service account file not found: {sa_path}",
            details={"path": str(sa_path)},
        )

    return HealthCheck(
        name="service_account",
        status="pass",
        message="Service account file accessible",
        details={"path": str(sa_path)},
    )

def check_drive_connectivity(profile_config) -> HealthCheck:
    """Test Drive API connectivity."""
    try:
        from gsift.core.drive import create_drive_service
        drive = create_drive_service(profile_config.service_account)
        # Light API call to verify connectivity
        drive.service.about().get(fields="user").execute()
        return HealthCheck(
            name="drive_api",
            status="pass",
            message="Drive API connection successful",
        )
    except Exception as e:
        return HealthCheck(
            name="drive_api",
            status="fail",
            message=f"Drive API connection failed: {e}",
            details={"error": str(e)},
        )
```

### Enhanced Search with Pagination
```python
# Modify search command in main.py
@app.command()
def search(
    ctx: typer.Context,
    query: str = typer.Argument(..., help="Search query"),
    limit: int = typer.Option(25, "--limit", "-n", help="Max results"),
    offset: int = typer.Option(0, "--offset", help="Skip first N results"),
    # ... other options
) -> None:
    # ... existing setup ...

    results = searcher.search(
        query=query,
        user_email=user_email,
        limit=limit,
        offset=offset,  # Pass offset to searcher
        # ...
    )

    # Get total count for pagination (separate query)
    total_count = vector_store.collection.count()  # Approximate

    if json_output:
        output = format_response(
            results=[r.to_dict() for r in results],
            query=query,
            total_count=total_count,
            offset=offset,
        )
        typer.echo(output)
```

### Human-Readable Summary Truncation
```python
# Pattern for truncating summaries in human output
def truncate_summary(summary: str, max_length: int = 150) -> str:
    """Truncate summary for human display.

    Truncates at word boundary, adds ellipsis.
    """
    if len(summary) <= max_length:
        return summary

    # Find last space before limit
    truncated = summary[:max_length]
    last_space = truncated.rfind(" ")
    if last_space > max_length // 2:
        truncated = truncated[:last_space]

    return truncated.rstrip(".,;:") + "..."
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Simple JSON arrays | Envelope with metadata | gh CLI pattern | Agents can paginate reliably |
| Exit code 1 for all errors | 0/1/2/4 convention | gh CLI standard | Agents can detect auth vs error |
| Verbose by default | Quiet by default | Agent-first design | Clean stdout for piping |

**Deprecated/outdated:**
- Rich tables for CLI output: Decision to use plain text (no `rich` dependency)
- Interactive prompts: Not suitable for agent consumption

## Open Questions

Things that couldn't be fully resolved:

1. **Exact total_count for search**
   - What we know: ChromaDB `collection.count()` returns total vectors, not filtered count
   - What's unclear: How to efficiently count permission-filtered results
   - Recommendation: Return `total_count` as vector count with note that actual results may differ due to permissions; or use `null` to indicate "unknown total"

2. **Summary truncation length**
   - What we know: User specified 200 chars in search command
   - What's unclear: Optimal length for different contexts
   - Recommendation: Use 150 chars for status/list views, full summary in JSON, configurable via constant

3. **Color in terminal output**
   - What we know: CONTEXT.md leaves to Claude's discretion
   - What's unclear: Whether to add color at all (requires `rich` or ANSI codes)
   - Recommendation: Skip colors for v1. Plain text is more portable and pipeable.

## Sources

### Primary (HIGH confidence)
- `/home/ubuntu/tools/gdrive-index/src/gsift/cli/main.py` - Existing CLI implementation
- `/home/ubuntu/tools/gdrive-index/.planning/phases/06-cli-output/06-CONTEXT.md` - User decisions
- `gh` CLI documentation (`gh help formatting`, `gh help exit-codes`) - CLI patterns

### Secondary (MEDIUM confidence)
- [gh pr-review blog](https://agyn.io/blog/gh-pr-review-cli-agent-workflows) - Agent-friendly CLI design principles
- [API pagination best practices](https://www.merge.dev/blog/api-pagination-best-practices) - Offset-based pagination patterns

### Tertiary (LOW confidence)
- WebSearch results for CLI doctor patterns - Verified against wp-cli/doctor-command

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - Using existing dependencies
- Architecture: HIGH - Extending existing patterns
- Pitfalls: MEDIUM - Derived from gh CLI patterns and general best practices

**Research date:** 2026-02-02
**Valid until:** 2026-03-02 (30 days - stable domain)
