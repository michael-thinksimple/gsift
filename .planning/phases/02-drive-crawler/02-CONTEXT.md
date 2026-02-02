# Phase 2: Drive Crawler - Context

**Gathered:** 2026-02-02
**Status:** Ready for planning

<domain>
## Phase Boundary

Service account authenticates with Drive API, crawls specified paths recursively, and captures file metadata with permissions into SQLite. This phase establishes the indexing pipeline foundation. Content extraction and embedding generation are separate phases.

</domain>

<decisions>
## Implementation Decisions

### Operational model
- CLI command (`gsift index`) run manually or via cron
- Quiet by default — only errors to stderr
- `-v` flag enables progress output
- Exit codes: 0 success, non-zero failure

### Path specification
- Paths specified in YAML config file (not CLI arguments)
- Accept both folder IDs and full Drive URLs, auto-detect format
- Config-only approach fits service/automation use case

### Crawl behavior
- Unlimited depth — crawl everything under specified paths
- Crawl all file types — no filtering at crawl time
- Always re-fetch metadata on each crawl (catches permission changes)
- Track modifiedTime to inform downstream re-processing decisions
- Auto-handle Drive API rate limits — respect quotas, retry on 429

### Progress & resumption
- `--resume` flag picks up from last checkpoint after interruption
- Without flag, crawl restarts from beginning (idempotent)
- Checkpoint state stored in SQLite (same DB as metadata)

### Permission capture
- Full metadata: email/domain, role, type (user/group/domain/anyone), expiration, inherited flag
- Store permissions as API returns (includes inherited, marked as such)
- Capture "anyone with link" and "anyone in domain" permissions

### Claude's Discretion
- Checkpoint table schema design
- Exact retry/backoff strategy for rate limits
- Page token handling for Drive API pagination
- Crawl ordering (breadth-first vs depth-first)

</decisions>

<specifics>
## Specific Ideas

- Crawler designed for cron/automation — LLMs may help set up the scheduling
- modifiedTime tracking enables smart re-processing in later phases (skip unchanged files for embeddings)
- Permission storage supports fast search filtering without parent traversal

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 02-drive-crawler*
*Context gathered: 2026-02-02*
