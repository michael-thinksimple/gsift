---
phase: 06
plan: 01
subsystem: cli
tags: [status, doctor, diagnostics, cli]
completed: 2026-02-02
duration: 3 min

dependency_graph:
  requires:
    - 01-01 (core config)
    - 01-02 (storage layer)
  provides:
    - gsift status command
    - gsift doctor command
    - get_status_stats aggregation method
  affects:
    - 06-02 (may use status/doctor in documentation)

tech_stack:
  added: []
  patterns:
    - HealthCheck dataclass for structured health results

file_tracking:
  key_files:
    created: []
    modified:
      - src/gsift/storage/metadata.py
      - src/gsift/cli/main.py

decisions:
  - id: "06-01-01"
    choice: "HealthCheck dataclass pattern"
    rationale: "Structured output for checks enables JSON serialization"
  - id: "06-01-02"
    choice: "Warnings vs failures for missing resources"
    rationale: "Missing database/vector store is warn (expected before first run), missing profile is fail (config error)"

metrics:
  duration_minutes: 3
  tasks_completed: 3
  commits: 3
---

# Phase 6 Plan 01: Status and Doctor Commands Summary

**One-liner:** CLI commands for index statistics (status) and system health validation (doctor) with structured JSON output.

## What Was Built

### 1. get_status_stats Method (metadata.py)
Added aggregation method to SQLiteMetadataStore that queries:
- Total file count
- Files extracted/summarized/embedded/failed
- Last crawl timestamp
- Last process timestamp

Uses SQLAlchemy `func.count` with `case` expressions for efficient aggregation in a single query.

### 2. Status Command (main.py)
```bash
gsift status              # Human-readable output
gsift --json status       # Machine-readable JSON
gsift --profile work status
```

Output includes:
- File counts by processing state
- Vector count from ChromaDB
- Timestamps for last crawl/process
- Handles empty index gracefully (exit 0 with message)

### 3. Doctor Command (main.py)
```bash
gsift doctor              # Health check with icons
gsift --json doctor       # Structured checks array
gsift --profile work doctor
```

Performs 7 health checks:
1. **config_file** - Validates config.yaml exists and parses
2. **profile** - Confirms requested profile exists
3. **service_account** - Validates SA file and JSON structure
4. **drive_api** - Tests Drive API connectivity (if SA valid)
5. **oauth_token** - Checks user authentication status
6. **database** - Verifies metadata.db integrity
7. **vector_store** - Checks ChromaDB status

Each check returns pass/warn/fail with details. Exit code is 1 if any failures.

## Key Implementation Details

### HealthCheck Dataclass
```python
@dataclass
class HealthCheck:
    name: str
    status: str  # "pass", "warn", "fail"
    message: str
    details: dict[str, Any] = field(default_factory=dict)
```

### Status Query Pattern
```python
status_query = session.query(
    func.count(case((ProcessingStatus.extraction_status == "completed", 1))),
    func.count(case((ProcessingStatus.summary_status == "completed", 1))),
    # ...
).select_from(File).outerjoin(ProcessingStatus).first()
```

## Commits

| Hash | Type | Description |
|------|------|-------------|
| 39276e7 | feat | get_status_stats method to SQLiteMetadataStore |
| acca783 | feat | status command to CLI |
| ad274bd | feat | doctor command with health checks |

## Deviations from Plan

None - plan executed exactly as written.

## Verification Results

| Check | Result |
|-------|--------|
| gsift status --help | Shows documentation |
| gsift status | Shows "No index found" (expected) |
| gsift --json status | Valid JSON output |
| gsift doctor --help | Shows documentation |
| gsift doctor | Shows health checks with exit 1 |
| gsift --json doctor | Valid JSON with checks array |
| Both respect --profile | Confirmed |

## Requirements Coverage

- CLI-04: `gsift status` for index status - DONE
- CLI-05: `gsift status` shows file counts and timestamps - DONE
- CLI-06: Exit codes (0 for success, 1 for failure) - DONE
- CLI-07: --json flag for machine output - DONE (inherited from main callback)

## Next Phase Readiness

Phase 6 Plan 02 (Search Output Formatting) can proceed. No blockers.
