# Phase 6: CLI & Output - Context

**Gathered:** 2026-02-02
**Status:** Ready for planning

<domain>
## Phase Boundary

Complete CLI interface with JSON output optimized for LLM/agent consumption. Add `status` and `doctor` commands, enhance JSON output with metadata envelopes, and implement pagination. Human-readable output remains simple and pipeable.

Note: Most CLI commands (`index`, `process`, `search`, `auth`) already exist from Phase 5. This phase adds missing commands and polishes output formatting.

</domain>

<decisions>
## Implementation Decisions

### Status Command
- Show counts by status: indexed, processed (extracted/summarized), embedded, failed
- Include timestamps: last crawl time, last process time
- Separate from diagnostics — `status` shows state, `doctor` validates health

### Doctor Command
- Claude's discretion on specific checks, but should validate:
  - Config file validity and accessibility
  - Service account file accessible
  - Drive API connectivity (if credentials valid)
  - OAuth token validity (if authenticated)
  - Database/vector store integrity as appropriate

### JSON Output Structure
- Full metadata by default — include all file metadata, summaries, URLs, scores
- Use agent-friendly envelope with operational metadata:
  ```json
  {
    "status": "success",
    "query": "...",          // echo back what was requested
    "total_count": 47,       // total matching results
    "returned_count": 25,    // results in this response
    "offset": 0,             // current offset
    "results": [...]
  }
  ```
- Keep existing error format: `{ "error": { "code": "...", "message": "...", "details": {...} } }`

### Pagination
- Offset-based: `--limit` and `--offset` flags
- Always include `total_count` in response — agents need to know if more exists
- Default limit: 25 results (changed from current 10)

### Human-Readable Output
- Plain text with numbered lists and indented details (no tables, no rich dependency)
- Quiet by default — results to stdout only, errors to stderr
- `-v` flag adds status messages for human debugging
- Long summaries: Claude's discretion on truncation approach

### Claude's Discretion
- Summary truncation length/method for human output
- Color usage (if any) for terminal emphasis
- Specific doctor command checks beyond the ones listed
- Status command exact formatting

</decisions>

<specifics>
## Specific Ideas

- Follow agent-friendly CLI patterns like `gh` (GitHub CLI) — clean stdout, metadata in JSON, quiet by default
- Search JSON should include enough context that an agent understands what it got without remembering what it asked for (echo query, filters, etc.)

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 06-cli-output*
*Context gathered: 2026-02-02*
