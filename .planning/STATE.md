# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-02-05)

**Core value:** AI agents can find relevant files in Google Drive with semantic search, respecting the authenticated user's permissions.
**Current focus:** v1.0 complete — ready for next milestone

## Current Position

Milestone: v1.0 MVP (SHIPPED 2026-02-05)
Phases: 8/8 complete
Plans: 23/23 complete
Status: Milestone complete, ready for v1.1 planning
Last activity: 2026-02-05 - v1.0 milestone shipped

Progress: [██████████] v1.0 SHIPPED

## Performance Metrics

**Velocity:**
- Total plans completed: 23
- Average duration: 2.9 min
- Total execution time: 67 min

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 01-foundation | 2 | 7 min | 3.5 min |
| 02-drive-crawler | 3 | 11 min | 3.7 min |
| 03-content-extraction | 3 | 9 min | 3 min |
| 04-embeddings | 3 | 10 min | 3.3 min |
| 05-search-core | 3 | 6 min | 2 min |
| 06-cli-output | 3 | 8 min | 2.7 min |
| 07-media-processing | 3 | 9 min | 3 min |
| 08-incremental-sync | 3 | 7 min | 2.3 min |

**Recent Trend:**
- Last 5 plans: 07-02 (3 min), 07-03 (2 min), 08-01 (2 min), 08-02 (3 min), 08-03 (2 min)
- Trend: Stable

*Updated after each plan completion*

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

| Phase | Decision | Rationale |
|-------|----------|-----------|
| 01-01 | Protocol over ABC | Structural typing more Pythonic |
| 01-01 | XDG via platformdirs | Cross-platform compatibility |
| 01-01 | Profile-based data dirs | Multi-index support |
| 01-02 | session.merge() for upsert | Cleaner than check-then-insert/update |
| 01-02 | ChromaDB cosine similarity | Standard metric for embeddings |
| 01-02 | GsiftError dataclass | Simple error structure without Pydantic overhead |
| 02-01 | Drive read-only scope | Principle of least privilege for indexing |
| 02-01 | 25+ char ID validation | Matches actual Google Drive ID format |
| 02-01 | Field validator for paths | Ergonomic YAML config (strings or objects) |
| 02-02 | BFS via deque | Natural folder-level checkpoint boundaries |
| 02-02 | tenacity for retry | Industry-standard exponential backoff |
| 02-02 | is_retryable_error predicate | Retry 429, 5xx, 403 userRateLimitExceeded |
| 02-03 | Delete-then-insert for permissions | Captures changes on re-crawl |
| 02-03 | drive_id on File model | Shared Drive support (null for My Drive) |
| 03-01 | Separate extraction/summary status | Independent tracking of extraction vs summarization |
| 03-01 | Extractor Protocol pattern | Structural typing for pluggable extractors |
| 03-02 | Drive Export text/plain for Docs | Includes alt-text from images inline |
| 03-02 | Slides API with boundary markers | "Slide N:" markers preserve slide structure |
| 03-02 | gspread for Sheets export | Multi-tab with H2 headers per user requirement |
| 03-02 | Docling markdown for PDF/DOCX | Unified extraction with alt-text preservation |
| 03-03 | LiteLLM for LLM abstraction | Supports multiple providers via unified API |
| 03-03 | Proportional max_tokens | Scale response size based on content length |
| 03-03 | No application-level truncation | LLM provider handles context limits per user requirement |
| 04-01 | EmbeddingConfig follows LLMConfig pattern | Consistency across config models |
| 04-01 | embedding_hash for change detection | Re-embed only when content changes |
| 04-01 | Embedding requires summary | Files must be summarized before embedding |
| 04-02 | Compose text as path+name+summary | Full path for context per CONTEXT.md |
| 04-02 | Dimension validation before embedding | Prevents cryptic ChromaDB errors on model change |
| 04-02 | Lazy model loading | Defer ~90MB download until first use |
| 04-03 | File.processing_status relationship name | Matches CLI usage pattern |
| 05-01 | openid + userinfo.email scopes only | Use indexed permissions, not live API |
| 05-01 | Profile-based OAuth token storage | Matches existing profile pattern |
| 05-01 | oauth_client_secret in ProfileConfig | Same pattern as service_account |
| 05-02 | Inline filter syntax with quoted values | Support spaces in folder names |
| 05-02 | Case-insensitive email/domain matching | Standard practice for identity comparison |
| 05-02 | Fetch 3x limit from ChromaDB | Account for permission filtering reducing results |
| 05-03 | auth_app as Typer subcommand group | Keeps auth commands organized under gsift auth |
| 05-03 | Authentication check before search | Ensures permission filtering works correctly |
| 06-01 | HealthCheck dataclass pattern | Structured output for checks enables JSON serialization |
| 06-01 | Warnings vs failures for missing resources | Missing database/vector store is warn (expected before first run), missing profile is fail (config error) |
| 06-02 | format_response helper in errors.py | Reusable JSON envelope formatting for consistent output |
| 06-02 | Offset after permission filtering | Skip valid results only for accurate pagination |
| 06-02 | Default limit 25 for search | Agent consumption needs more results per request |
| 06-02 | Approximate total_count from collection | Actual count varies by user permissions |
| 06-03 | Optional datetime fields with None defaults | Backwards compatibility with existing code |
| 06-03 | ISO 8601 isoformat() for JSON dates | Standard format parseable by all consumers |
| 07-01 | VisionConfig follows LLMConfig pattern | Consistency across config models |
| 07-01 | MediaConfig.enabled toggle | Easy disable of all media processing |
| 07-01 | Whisper base model default | Balance of speed vs transcription quality |
| 07-01 | ffmpeg check as warning | Graceful degradation when not installed |
| 07-02 | Images via LiteLLM vision API | Provider-agnostic vision, consistent with LLM pattern |
| 07-02 | Videos via local Whisper | No API costs, full control, timestamp support |
| 07-02 | Animated GIFs: first + last frames | Representative coverage without excessive API calls |
| 07-02 | Silent videos: metadata-only | Frame sampling adds complexity with minimal value |
| 07-02 | RAW formats: optional rawpy | Graceful error if not installed |
| 07-03 | Media description as summary | Skip LLM summarization for media files |
| 07-03 | summary_for_embed variable | Unifies embedding path for docs and media |
| 08-01 | Single-row sync state table | One sync state per profile, simplifies upsert |
| 08-01 | file_id as retry queue PK | One retry entry per file, updates on repeated failures |
| 08-01 | Comprehensive changes API fields | Single API call provides all data needed |
| 08-01 | Lazy model imports in methods | Avoid circular imports, follows existing pattern |
| 08-02 | Moved files get UPDATE_METADATA action | Preserve embeddings, only update path |
| 08-02 | Renamed files get REPROCESS action | Embedding regeneration needed (composition change) |
| 08-02 | Content change via md5_checksum comparison | Triggers reprocess when file content differs |
| 08-02 | hash_paths() for indexed path detection | Force full re-index when config paths change |
| 08-03 | Auto-detect mode based on sync token | Seamless UX - "just works" |
| 08-03 | Save sync token after full crawl | Enables future incremental syncs automatically |
| 08-03 | 410 error triggers fallback with warning | User sees warning, sync continues via full re-index |

### Pending Todos

None.

### Blockers/Concerns

None.

## Session Continuity

Last session: 2026-02-03T14:15:53Z
Stopped at: Completed 08-03-PLAN.md
Resume file: None
