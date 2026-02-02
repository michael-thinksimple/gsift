# Phase 5: Search Core - Context

**Gathered:** 2026-02-02
**Status:** Ready for planning

<domain>
## Phase Boundary

OAuth-authenticated users can perform semantic search with permission filtering. User authenticates via browser, identity is used to filter results to files they can access. Search combines semantic matching with metadata filters.

</domain>

<decisions>
## Implementation Decisions

### OAuth flow UX
- Local server callback (InstalledAppFlow.run_local_server) — Google's standard for CLI tools
- OAuth tokens stored per profile, matching existing --profile pattern
- `gsift auth` (no args) shows current identity/status — follows gcloud/gh patterns
- `gsift auth login` initiates OAuth flow
- `gsift auth logout` clears token
- Session expiry/revocation handling: Claude's discretion

### OAuth scopes
- Claude decides based on permission filtering approach (drive.readonly vs drive.metadata.readonly)

### Search behavior
- Natural language queries with optional metadata filters
- Hybrid: semantic search on embeddings + structured filters
- Filter syntax: both inline (`type:doc folder:Finance`) and CLI flags (`--type=doc --folder=Finance`)
- Filterable fields: all indexed metadata (type, folder, date, size, owner)
- Folder-scoped search is recursive by default

### Permission filtering
- Use indexed permissions (fast, can be stale) — no live API verification
- Effective permissions already flattened during crawl (inherited marked with flag)
- Match against: user email, domain permissions, "anyone with link"
- Skip group membership expansion for v1 (would require Admin API)
- Return results even if permissions may be stale — user gets access denied on click

### Result presentation
- Default fields: reasonable core set (id, name, mimeType, webViewLink, summary, score)
- `--fields` flag to customize output fields
- Relevance score: numeric (0.0-1.0 cosine similarity)
- Default limit: 10 results (sensible for LLM context)
- `--limit` flag to adjust

### Claude's Discretion
- OAuth scope selection (read-only vs metadata-only)
- Token refresh/expiry handling
- Minimum relevance threshold (or no threshold)
- Default field set composition
- Error messaging for unauthenticated state

</decisions>

<specifics>
## Specific Ideas

- Profile-based OAuth matches existing profile pattern for service account and config
- Permission matching uses what's already indexed — no additional API calls
- Filters support both inline query syntax and CLI flags for flexibility

</specifics>

<deferred>
## Deferred Ideas

- Group membership expansion — requires Admin API and adds complexity
- Live permission verification — could add as optional mode in future

</deferred>

---

*Phase: 05-search-core*
*Context gathered: 2026-02-02*
