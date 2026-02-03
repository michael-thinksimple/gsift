# Phase 8: Incremental Sync - Context

**Gathered:** 2026-02-03
**Status:** Ready for planning

<domain>
## Phase Boundary

Efficiently update index with only changed files via Google Drive Changes API. Detects modifications, deletions, and new files since last sync. Persists change token for subsequent syncs.

</domain>

<decisions>
## Implementation Decisions

### Sync Invocation
- Auto-detect mode: `gsift index` checks for change token — incremental if exists, full if not
- `--full` flag forces full re-index, discarding existing token
- No separate `gsift sync` command — single `gsift index` handles both modes
- If no token exists: warn that full index is being performed, then proceed

### Change Handling
- Moved files: update metadata in place (same file ID keeps embeddings/summary)
- Renamed files: re-generate embedding (path+name+summary composition changes)
- Trashed files: remove from index entirely (not searchable)
- Permission changes: sync permissions on any changed file (critical for search filtering)

### Progress & Output
- Multi-mode output: default summary, `--quiet`, `--verbose`, `--json`
- Default: progress bar during sync + summary at end ("12 updated, 3 deleted, 5 new")
- `--quiet`: no output, just exit code (for cron)
- `--verbose`: show each file as processed
- `--json`: structured output with counts and any errors
- Continue on error: process all files possible, summarize failures at end

### Error Recovery
- Simple retry queue: track failed file IDs in SQLite, retry on next sync
- API quota exceeded: save progress cleanly, exit with error. Next run continues.
- Invalid/expired token: warn, fall back to full re-index automatically
- Config path changes: detect and warn that new paths need full index

### Dry Run
- `--dry-run` flag: preview what would change without modifying index
- Token not updated during dry-run — same changes appear on real run

### Claude's Discretion
- Exact progress bar implementation (rich, tqdm, or simple counter)
- Retry queue table schema details
- Batching strategy for large change sets
- Exact warning message formatting

</decisions>

<specifics>
## Specific Ideas

- "Just run `gsift index` and it does the right thing" — agent-friendly, no mode switching
- Best practice patterns: warn-then-proceed for missing token, flags for escape hatches
- Reliability without complexity: retry queue over two-phase commit

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 08-incremental-sync*
*Context gathered: 2026-02-03*
