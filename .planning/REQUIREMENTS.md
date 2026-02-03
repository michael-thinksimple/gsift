# Requirements: sift

**Defined:** 2026-02-01
**Core Value:** AI agents can find relevant files in Google Drive with semantic search, respecting the authenticated user's permissions.

## v1 Requirements

Requirements for initial release. Each maps to roadmap phases.

### Indexing

- [x] **INDEX-01**: Service account can crawl specified Drive paths recursively
- [x] **INDEX-02**: Capture file metadata (name, mimeType, modifiedTime, createdTime, size, parents, webViewLink)
- [x] **INDEX-03**: Capture permissions for each file (who has access, with what role)
- [x] **INDEX-04**: Support both My Drive and Shared Drives
- [x] **INDEX-05**: Incremental sync via Changes API (only re-process changed files)
- [x] **INDEX-06**: Store metadata and permissions in SQLite

### Content Extraction

- [x] **CONT-01**: Extract content from Google Docs (export as text)
- [x] **CONT-02**: Extract content from Google Sheets (export as CSV/text)
- [x] **CONT-03**: Extract content from Google Slides (export as text)
- [x] **CONT-04**: Extract content from PDF files
- [x] **CONT-05**: Extract content from DOCX files
- [x] **CONT-06**: Generate descriptions for images via vision model
- [x] **CONT-07**: Generate descriptions for videos (transcription/vision)

### Processing

- [x] **PROC-01**: Generate LLM summaries for each file's content
- [x] **PROC-02**: Create embeddings from combined path + name + summary
- [x] **PROC-03**: Store embeddings in ChromaDB with file references
- [x] **PROC-04**: Track processing state (pending, processed, failed)

### Search

- [x] **SRCH-01**: Semantic search over path/name/summary embeddings
- [x] **SRCH-02**: Filter results by authenticated user's permissions
- [x] **SRCH-03**: Support folder-scoped search (within specific paths)
- [x] **SRCH-04**: Return relevance scores with results

### Authentication

- [x] **AUTH-01**: Service account authentication for indexing operations
- [x] **AUTH-02**: OAuth CLI flow for user authentication (search operations)
- [x] **AUTH-03**: Determine user identity from OAuth token for permission filtering

### Output

- [x] **OUT-01**: JSON output format for all commands
- [x] **OUT-02**: Include full metadata in search results (ID, name, path, mimeType, dates, size)
- [x] **OUT-03**: Include summaries in search results
- [x] **OUT-04**: Include webViewLink and download URL in results
- [x] **OUT-05**: Support pagination (limit/offset or cursor-based)

### CLI

- [x] **CLI-01**: `sift index <paths>` — crawl specified Drive paths
- [x] **CLI-02**: `sift process` — generate summaries and embeddings
- [x] **CLI-03**: `sift search <query>` — semantic search with permission filtering
- [x] **CLI-04**: `sift status` — show index state and statistics
- [x] **CLI-05**: `sift auth` — manage OAuth authentication
- [x] **CLI-06**: Proper exit codes (0 success, non-zero failure)
- [x] **CLI-07**: Structured error messages in stderr

### Architecture

- [ ] **ARCH-01**: Core logic implemented as a Python library (not embedded in CLI)
- [ ] **ARCH-02**: CLI is a thin wrapper that calls the library
- [ ] **ARCH-03**: Storage layer abstracted (interface for SQLite/ChromaDB, swappable)
- [ ] **ARCH-04**: Search/filter logic separated from transport (enables future API)

## v2 Requirements

Deferred to future release. Tracked but not in current roadmap.

### Enhanced Search

- **SRCH-05**: Hybrid search (BM25 keyword + semantic combined)
- **SRCH-06**: Cross-encoder reranking for precision
- **SRCH-07**: Query suggestions/autocomplete

### Additional Formats

- **CONT-08**: Excel (.xlsx) content extraction
- **CONT-09**: PowerPoint (.pptx) content extraction
- **CONT-10**: Plain text and markdown files

### Operations

- **OPS-01**: Scheduled sync (cron-style)
- **OPS-02**: Index health monitoring
- **OPS-03**: Embedding model migration tooling

## Out of Scope

Explicitly excluded. Documented to prevent scope creep.

| Feature | Reason |
|---------|--------|
| Real-time sync | Complexity vs value; Changes API has inherent latency anyway. Use scheduled incremental sync. |
| Interactive TUI mode | Target is AI agents, not humans. JSON output is the interface. |
| Built-in RAG/chat interface | This is a search tool; caller handles RAG conversation. |
| PDF OCR for scanned documents | Slow, error-prone, expensive. Recommend Google's built-in OCR as preprocessing. |
| Custom embedding model selection | Pick one good default; don't fragment testing/compatibility. |
| Multi-account in single index | Permission model becomes impossible. One index per service account scope. |
| File content caching/storage | Storage explosion, staleness, security. Index metadata + embeddings only. |
| Web UI dashboard | Scope creep, maintenance burden. CLI-only for v1. |
| Complex ACL simulation | Drive ACLs are complex. Store snapshots; filter at query time. |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| INDEX-01 | Phase 2 | Complete |
| INDEX-02 | Phase 2 | Complete |
| INDEX-03 | Phase 2 | Complete |
| INDEX-04 | Phase 2 | Complete |
| INDEX-05 | Phase 8 | Complete |
| INDEX-06 | Phase 2 | Complete |
| CONT-01 | Phase 3 | Complete |
| CONT-02 | Phase 3 | Complete |
| CONT-03 | Phase 3 | Complete |
| CONT-04 | Phase 3 | Complete |
| CONT-05 | Phase 3 | Complete |
| CONT-06 | Phase 7 | Complete |
| CONT-07 | Phase 7 | Complete |
| PROC-01 | Phase 3 | Complete |
| PROC-02 | Phase 4 | Complete |
| PROC-03 | Phase 4 | Complete |
| PROC-04 | Phase 4 | Complete |
| SRCH-01 | Phase 5 | Complete |
| SRCH-02 | Phase 5 | Complete |
| SRCH-03 | Phase 5 | Complete |
| SRCH-04 | Phase 5 | Complete |
| AUTH-01 | Phase 2 | Complete |
| AUTH-02 | Phase 5 | Complete |
| AUTH-03 | Phase 5 | Complete |
| OUT-01 | Phase 6 | Complete |
| OUT-02 | Phase 6 | Complete |
| OUT-03 | Phase 6 | Complete |
| OUT-04 | Phase 6 | Complete |
| OUT-05 | Phase 6 | Complete |
| CLI-01 | Phase 6 | Complete |
| CLI-02 | Phase 6 | Complete |
| CLI-03 | Phase 6 | Complete |
| CLI-04 | Phase 6 | Complete |
| CLI-05 | Phase 6 | Complete |
| CLI-06 | Phase 1 | Complete |
| CLI-07 | Phase 1 | Complete |
| ARCH-01 | Phase 1 | Complete |
| ARCH-02 | Phase 1 | Complete |
| ARCH-03 | Phase 1 | Complete |
| ARCH-04 | Phase 1 | Complete |

**Coverage:**
- v1 requirements: 37 total
- Mapped to phases: 37
- Unmapped: 0

---
*Requirements defined: 2026-02-01*
*Last updated: 2026-02-03 after Phase 8 completion*
