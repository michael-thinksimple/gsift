# Roadmap: gsift

## Overview

gsift is built in two macro-phases: indexing (service account crawls metadata and content, generates embeddings) and search (OAuth user queries with permission filtering). The roadmap follows this dependency chain: foundation and architecture first, then Drive API integration for metadata crawling, content extraction pipeline, embedding generation, OAuth-based search with permission filtering, CLI polish, LLM summarization, and finally incremental sync. Each phase delivers a verifiable capability that builds toward the core value: AI agents finding relevant Drive files with semantic search, respecting user permissions.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Foundation** - Project structure, storage abstractions, core architecture
- [x] **Phase 2: Drive Crawler** - Service account auth, metadata crawling, permission capture
- [x] **Phase 3: Content Extraction** - Text extraction from Google Docs, PDF, DOCX
- [x] **Phase 4: Embeddings** - Vector generation and ChromaDB storage
- [x] **Phase 5: Search Core** - OAuth auth, semantic search, permission filtering
- [x] **Phase 6: CLI & Output** - Full CLI commands, JSON output, pagination
- [x] **Phase 7: Media Processing** - Image descriptions, video transcription, LLM summaries
- [x] **Phase 8: Incremental Sync** - Changes API integration, delta updates

## Phase Details

### Phase 1: Foundation
**Goal**: Establish project structure with hostable architecture (library + thin CLI) and storage abstractions
**Depends on**: Nothing (first phase)
**Requirements**: ARCH-01, ARCH-02, ARCH-03, ARCH-04, CLI-06, CLI-07
**Success Criteria** (what must be TRUE):
  1. Python package structure exists with src/gsift layout matching architecture spec
  2. Storage interfaces defined (abstract base classes for metadata and vector stores)
  3. SQLite implementation of metadata storage interface exists
  4. ChromaDB implementation of vector storage interface exists
  5. CLI entry point returns proper exit codes (0 success, non-zero failure)
**Plans**: 2 plans

Plans:
- [x] 01-01-PLAN.md - Package scaffolding, storage interfaces, configuration system
- [x] 01-02-PLAN.md - Storage implementations (SQLite, ChromaDB) and CLI entry point

### Phase 2: Drive Crawler
**Goal**: Service account can crawl Drive paths and capture file metadata with permissions into SQLite
**Depends on**: Phase 1
**Requirements**: INDEX-01, INDEX-02, INDEX-03, INDEX-04, INDEX-06, AUTH-01
**Success Criteria** (what must be TRUE):
  1. Service account authenticates successfully with Drive API
  2. Crawler recursively traverses specified Drive paths
  3. File metadata stored in SQLite (name, mimeType, modifiedTime, createdTime, size, parents, webViewLink)
  4. Permissions captured for each file (who has access, with what role)
  5. Both My Drive and Shared Drives supported
**Plans**: 3 plans

Plans:
- [x] 02-01-PLAN.md — Service account auth, Drive API wrapper, config extension for index paths
- [x] 02-02-PLAN.md — BFS crawler with pagination, rate limiting, and checkpoint/resume
- [x] 02-03-PLAN.md — Permission extraction, metadata storage, and CLI index command

### Phase 3: Content Extraction
**Goal**: Extract text content from common document formats and generate LLM summaries
**Depends on**: Phase 2
**Requirements**: CONT-01, CONT-02, CONT-03, CONT-04, CONT-05, PROC-01
**Success Criteria** (what must be TRUE):
  1. Google Docs export as text and content captured
  2. Google Sheets export as CSV/text and content captured
  3. Google Slides export as text and content captured
  4. PDF files have text content extracted
  5. DOCX files have text content extracted
  6. LLM summaries generated for all extracted content
**Plans**: 3 plans

Plans:
- [x] 03-01-PLAN.md — Dependencies, model extensions (summary column), extraction module structure
- [x] 03-02-PLAN.md — Google Workspace extractors (Docs, Sheets, Slides) and binary extractors (PDF, DOCX)
- [x] 03-03-PLAN.md — LLM summarizer with LiteLLM and gsift process CLI command

### Phase 4: Embeddings
**Goal**: Generate embeddings from summarized content and store in ChromaDB for semantic search
**Depends on**: Phase 3
**Requirements**: PROC-02, PROC-03, PROC-04
**Success Criteria** (what must be TRUE):
  1. Embeddings generated from combined path + name + summary
  2. Embeddings stored in ChromaDB with file references
  3. Processing state tracked (pending, processed, failed)
  4. Batch processing works with progress tracking
**Plans**: 3 plans

Plans:
- [x] 04-01-PLAN.md — EmbeddingConfig, schema extensions, metadata query methods
- [x] 04-02-PLAN.md — EmbeddingService, CLI integration (process --embed, embed command)
- [x] 04-03-PLAN.md — Gap closure: fix hash-based change detection (relationship name, process --embed hash passing)

### Phase 5: Search Core
**Goal**: OAuth-authenticated users can perform semantic search with permission filtering
**Depends on**: Phase 4
**Requirements**: AUTH-02, AUTH-03, SRCH-01, SRCH-02, SRCH-03, SRCH-04
**Success Criteria** (what must be TRUE):
  1. OAuth CLI flow authenticates user via browser
  2. User identity extracted from OAuth token for permission filtering
  3. Semantic search returns relevant files from ChromaDB
  4. Results filtered to only files user has permission to access
  5. Folder-scoped search works (within specific paths)
  6. Relevance scores included with results
**Plans**: 3 plans

Plans:
- [x] 05-01-PLAN.md — OAuth authentication module with token management and user identity extraction
- [x] 05-02-PLAN.md — Search engine core with query parsing, permission filtering, and relevance scoring
- [x] 05-03-PLAN.md — CLI integration for auth and search commands

### Phase 6: CLI & Output
**Goal**: Complete CLI interface with JSON output for LLM/agent consumption
**Depends on**: Phase 5
**Requirements**: CLI-01, CLI-02, CLI-03, CLI-04, CLI-05, OUT-01, OUT-02, OUT-03, OUT-04, OUT-05
**Success Criteria** (what must be TRUE):
  1. `gsift index <paths>` command crawls specified Drive paths
  2. `gsift process` command generates embeddings for pending files
  3. `gsift search <query>` command returns permission-filtered results
  4. `gsift status` command shows index state and statistics
  5. `gsift auth` command manages OAuth authentication
  6. All commands output JSON with full metadata, summaries, and URLs
  7. Pagination supported (limit/offset)
**Plans**: 3 plans

Plans:
- [x] 06-01-PLAN.md - Status and doctor commands with agent-friendly output
- [x] 06-02-PLAN.md - Agent-friendly JSON envelope with pagination
- [x] 06-03-PLAN.md - Gap closure: Add date/size metadata to SearchResult and JSON output

### Phase 7: Media Processing
**Goal**: Generate searchable descriptions for images and videos via vision models and audio transcription
**Depends on**: Phase 4
**Requirements**: CONT-06, CONT-07
**Success Criteria** (what must be TRUE):
  1. Images have LLM-generated descriptions via vision model
  2. Videos have audio transcription via local Whisper with timestamps
  3. Media descriptions stored in summary field for embedding
  4. Animated GIFs have keyframe descriptions
  5. Silent videos handled gracefully with metadata description
**Plans**: 3 plans

Plans:
- [x] 07-01-PLAN.md — VisionConfig, MediaConfig, dependencies, ffmpeg health check
- [x] 07-02-PLAN.md — MediaExtractor class with image description and video transcription
- [x] 07-03-PLAN.md — CLI integration: process command handles media files

### Phase 8: Incremental Sync
**Goal**: Efficiently update index with only changed files via Changes API
**Depends on**: Phase 6
**Requirements**: INDEX-05
**Success Criteria** (what must be TRUE):
  1. Changes API integration detects modified files since last sync
  2. Only changed files re-processed (not full re-index)
  3. Deleted files removed from index
  4. Change token persisted and used for subsequent syncs
**Plans**: 3 plans

Plans:
- [x] 08-01-PLAN.md — SyncState/RetryQueue models, Changes API methods, sync state persistence
- [x] 08-02-PLAN.md — IncrementalSync engine with change classification and processing
- [x] 08-03-PLAN.md — CLI integration: auto-detect mode, --full, --dry-run, progress bars

## Progress

**Execution Order:**
Phases execute in numeric order: 1 -> 2 -> 3 -> 4 -> 5 -> 6 -> 7 -> 8

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Foundation | 2/2 | Complete | 2026-02-02 |
| 2. Drive Crawler | 3/3 | Complete | 2026-02-02 |
| 3. Content Extraction | 3/3 | Complete | 2026-02-02 |
| 4. Embeddings | 3/3 | Complete | 2026-02-02 |
| 5. Search Core | 3/3 | Complete | 2026-02-02 |
| 6. CLI & Output | 3/3 | Complete | 2026-02-03 |
| 7. Media Processing | 3/3 | Complete | 2026-02-03 |
| 8. Incremental Sync | 3/3 | Complete | 2026-02-03 |

---
*Roadmap created: 2026-02-01*
*Phase 1 planned: 2026-02-02*
*Phase 2 planned: 2026-02-02*
*Phase 3 planned: 2026-02-02*
*Phase 4 planned: 2026-02-02*
*Phase 5 planned: 2026-02-02*
*Phase 7 planned: 2026-02-03*
*Phase 8 planned: 2026-02-03*
*Total phases: 8 | Total plans: 23 | Requirements: 37/37 mapped*
