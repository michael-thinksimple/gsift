# Project Research Summary

**Project:** sift - Google Drive Semantic Search CLI
**Domain:** Permission-aware semantic search over Google Drive for AI agents
**Researched:** 2026-02-01
**Confidence:** HIGH

## Executive Summary

Sift is a CLI tool that enables AI agents to perform semantic search over Google Drive with proper permission filtering. The research reveals this is a two-sided authentication problem: service accounts with domain-wide delegation for comprehensive indexing, and OAuth user authentication for permission-aware search. The core technical challenge is maintaining accurate permission filtering at query time while keeping embeddings fresh through incremental sync.

The recommended approach uses a two-phase indexing pattern (crawl metadata fast, process content separately) with Python 3.10+, ChromaDB for vectors, SQLAlchemy for metadata, and modern embedding models (nomic-embed-text-v1.5). Architecture separates concerns cleanly: metadata in SQLite, embeddings in ChromaDB, with query-time permission filtering against stored ACLs. This pattern scales well to 100K+ files and matches how production document search systems are built.

The highest-stakes risk is permission leakage — returning documents users shouldn't see. This must be addressed with query-time filtering, not just index-time caching. Secondary risks include rate limit exhaustion during bulk indexing, stale embeddings after document updates, and OAuth token expiration during long operations. All are preventable with proper patterns from the start.

## Key Findings

### Recommended Stack

Python 3.10+ is required by sentence-transformers and provides modern type hints for the entire stack. The core technologies form a cohesive ecosystem: Google's official APIs for Drive access, ChromaDB for embedded vector storage (2025 Rust rewrite delivers 4x performance), SQLAlchemy 2.0 for type-safe metadata storage, and Typer for CLI with automatic help generation.

**Core technologies:**
- **Python 3.10+**: Runtime — required by sentence-transformers, EOL for 3.8/3.9
- **google-api-python-client 2.188.0**: Google Drive API — official library with full Drive API v3 support
- **google-auth + google-auth-oauthlib**: Authentication — supports both service accounts and OAuth 2.0
- **SQLAlchemy 2.0.46**: Metadata ORM — type-safe, schema evolution with Alembic migrations
- **ChromaDB 1.4.1**: Vector database — embedded, zero setup, scales to 10M vectors locally
- **Typer 0.21.1**: CLI framework — type hints, auto-complete, pairs with Rich for output
- **sentence-transformers 5.2.2**: Embedding models — state-of-the-art, 10k+ models available
- **nomic-embed-text-v1.5**: Embedding model — 8192 token context, 768 dimensions, 86% top-5 accuracy
- **anthropic 0.77.0**: LLM for summarization — Claude for high-quality document summaries
- **Pydantic 2.12.5**: Data validation — type-safe models for Drive metadata and results

**Critical decisions:**
- Use ChromaDB over FAISS (persistence), Qdrant (overkill), or Pinecone (cloud-only)
- Use SQLAlchemy over Peewee (no migrations) or SQLModel (FastAPI-specific)
- Use nomic-embed-text over all-MiniLM-L6-v2 (outdated, 512 token limit)
- Avoid PyDrive/PyDrive2 (deprecated v2 API), oauth2client (deprecated)

### Expected Features

The feature landscape divides into three clear tiers: table stakes that users expect, differentiators that provide competitive advantage, and anti-features that seem good but create problems.

**Must have (table stakes):**
- OAuth authentication with browser flow
- Service account indexing with domain-wide delegation
- Basic metadata capture (name, mimeType, modifiedTime, size, parents)
- Permission-filtered search results (critical security requirement)
- Full-text content indexing for Google Docs, Sheets, PDF, DOCX
- JSON output format for agent consumption
- Exit codes and error handling for scripting

**Should have (competitive advantage):**
- Semantic/vector search (core value proposition)
- LLM-generated summaries (enables zero-fetch understanding)
- Hybrid search combining BM25 + vector (precision + recall)
- Incremental sync via Changes API (efficiency after initial crawl)
- Path-scoped indexing (index specific folders, not entire Drive)
- Relevance scoring with results (agents need confidence scores)
- Agent-optimized JSON schema (file_id, summary, direct URLs)
- Shared drive support (enterprise requirement)

**Defer (v2+):**
- Cross-encoder reranking (high effort, marginal gains until heavy usage)
- Query suggestions/autocomplete (nice-to-have after core search works)
- Custom embedding model selection (pick good default, avoid fragmentation)

**Anti-features (avoid):**
- Real-time sync (complexity nightmare, use scheduled incremental sync)
- Full Drive index by default (quota exhaustion, use path-scoped)
- Interactive TUI mode (target is agents, not humans)
- Built-in RAG interface (scope creep, let calling agent handle)
- PDF OCR for scanned docs (slow, expensive, error-prone)
- Multi-account in single index (permission model impossible)
- File content caching (storage explosion, staleness)

### Architecture Approach

The architecture follows a clean separation of concerns with two distinct operational modes: offline indexing (service account context) and runtime search (user OAuth context). Two-phase indexing (crawl then process) is essential — crawling is fast and cheap (API only), processing is slow and expensive (downloads, LLM, embeddings).

**Major components:**
1. **Crawl Command** — traverse Drive folders, collect metadata + permissions into SQLite (fast, resumable)
2. **Process Command** — download content, extract text, generate summaries, create embeddings, store in ChromaDB (slow, batchable)
3. **Search Command** — embed query, vector search with permission filtering, enrich results from SQLite, output JSON
4. **Permission Filter** — validate user access against stored permissions at query time (security-critical)
5. **Extractor Registry** — plugin pattern for file types (PDF, DOCX, TXT, Google Docs)
6. **Metadata Store (SQLite)** — files, permissions, processing status, sync tokens
7. **Vector Store (ChromaDB)** — embeddings with metadata including flattened permission lists

**Key patterns:**
- **Permission metadata filtering**: Store flattened ACLs (user emails, groups, domains) at index time, filter during vector query
- **Incremental sync with change tokens**: Use Drive Changes API to detect modifications since last sync
- **Extractor registry**: Select handler by MIME type, easy to add new formats
- **Dual authentication**: Service account for indexing, OAuth for search (different contexts)

**Project structure:**
```
src/sift/
├── cli/          # Command handlers (crawl, process, search, auth)
├── core/         # Business logic (crawler, processor, searcher, permissions)
├── extractors/   # File type handlers (pdf, docx, text, registry)
├── llm/          # LLM integration (summarizer, embedder)
├── storage/      # Data persistence (metadata SQLite, vectors ChromaDB, models)
├── auth/         # Authentication (service_account, oauth)
└── drive/        # Google Drive API wrapper (client, files, permissions)
```

### Critical Pitfalls

Research identified six critical failure modes that must be prevented from day one:

1. **Permission filtering bypass leading to data leakage** — Search returns docs user can't access. Happens when: permissions cached without refresh, group memberships change, shared drive inheritance modeled wrong. Prevention: query-time filtering against live permissions, test edge cases (user removed from group, file moved, "anyone with link"), fail closed on permission errors. This is a security vulnerability, not just a bug.

2. **Stale embeddings after document updates** — Document changes but embedding reflects old content. Happens when: batch indexing without proper delta sync, only checking modifiedTime (insufficient for Google Docs), no content hash tracking. Prevention: implement Changes API with stored pageToken, track md5Checksum for binaries, add indexed_at timestamp for debugging, support forced re-index.

3. **Rate limit exhaustion during bulk indexing** — API quota exceeded, incomplete indexes. Happens when: naive parallel requests, no exponential backoff, 12,000 queries/min limit ignored. Prevention: exponential backoff with jitter, adaptive rate limiting, proper pagination (1000 results max), batch where possible. Failure mode: 429/403 errors, hours-long indexing, mid-process failures.

4. **Embedding model dimension mismatch on upgrade** — New model has different dimensions (1536 vs 3072), vectors incompatible. Happens when: no model versioning, hardcoded dimensions, no migration plan. Prevention: store model identifier with vectors, version collection names (docs_ada002), validate dimensions on insert, document upgrade path.

5. **OAuth token expiration breaking long operations** — Access tokens expire after 1 hour, operations fail mid-process. Happens when: no proactive refresh, "Testing" mode 7-day limit, refresh token revoked. Prevention: refresh at 50-55 minutes proactively, handle invalid_grant gracefully, checkpoint/resume pattern for long operations.

6. **Service account domain-wide delegation exposure** — If key compromised, attacker can impersonate ANY domain user including admins. Happens when: keys in git repos, overly broad scopes, no rotation schedule, no monitoring. Prevention: minimize scopes (use .readonly), store in secret managers, rotate keys regularly, audit activity, consider alternatives where possible.

## Implications for Roadmap

Based on research, the roadmap should follow dependency chains with security and correctness built in from the start. The two-phase indexing pattern and dual authentication model structure the phases naturally.

### Phase 1: Core Indexing Foundation
**Rationale:** Must establish secure authentication and metadata collection before any content processing. Service account setup and permission model are foundational — getting these wrong creates security vulnerabilities. Two-phase indexing (crawl then process) is architectural, not an optimization.

**Delivers:**
- Service account authentication with domain-wide delegation
- Drive API crawler with pagination and rate limiting
- SQLite schema for files, permissions, processing status
- Permission extraction and flattening
- Basic CLI commands (crawl, status)

**Addresses features:**
- Service account indexing (table stakes)
- Basic metadata capture (table stakes)
- Rate limit handling (prevents Pitfall 3)

**Avoids pitfalls:**
- Pitfall 6: Service account security (proper key storage, scope minimization)
- Pitfall 3: Rate limit exhaustion (exponential backoff, pagination)
- Pitfall 1 foundation: Permission model designed correctly from start

**Research flags:** SKIP — well-documented Google APIs, standard patterns

### Phase 2: Content Processing Pipeline
**Rationale:** With metadata collected, now build the processing pipeline. Extractor registry pattern makes adding file types incremental. Embedding generation is the last step in the pipeline, depends on content extraction.

**Delivers:**
- Process command that consumes pending files from SQLite
- Extractor registry for file type handling
- PDF, DOCX, TXT, Google Docs extractors
- Embedding generation (nomic-embed-text-v1.5)
- ChromaDB integration with persistence
- Batch processing with progress tracking

**Uses stack:**
- sentence-transformers for embeddings
- ChromaDB for vector storage
- Extractor registry pattern from ARCHITECTURE.md

**Implements architecture:**
- File Processor component
- Embedding Generator component
- Vector Store wrapper

**Addresses features:**
- Full-text content indexing (table stakes)
- File type support (table stakes)
- Semantic search capability (differentiator)

**Avoids pitfalls:**
- Pitfall 2 foundation: Track processing state, md5Checksum for change detection
- Pitfall 4: Store embedding model version with vectors
- Two-phase pattern prevents fragile indexing (Anti-Pattern 2)

**Research flags:** MEDIUM — PDF/DOCX extraction has library choices, may need testing

### Phase 3: Permission-Aware Search
**Rationale:** Search depends on populated vector store and permission metadata. OAuth implementation is separate concern from indexing auth. Query-time permission filtering is security-critical.

**Delivers:**
- OAuth flow for CLI users (browser-based with token caching)
- User context extraction (email, groups, domain)
- Vector search with permission metadata filtering
- Result enrichment from SQLite (full paths, URLs)
- JSON output with agent-optimized schema
- Search command with relevance scoring

**Addresses features:**
- OAuth authentication (table stakes)
- Permission-filtered results (table stakes, security-critical)
- JSON output format (table stakes)
- Semantic/vector search (core differentiator)
- Relevance scoring (differentiator)

**Avoids pitfalls:**
- Pitfall 1: Query-time permission filtering (security requirement)
- Pitfall 5: OAuth token refresh logic (proactive at 50-55 min)
- Anti-Pattern 1: No real-time permission checks per result
- Anti-Pattern 4: Dual auth contexts properly separated

**Research flags:** MEDIUM — OAuth CLI flows need careful testing, permission filtering logic is complex

### Phase 4: LLM Summarization
**Rationale:** Summaries are high-value but optional for core search. Deferred to after basic search works to reduce initial complexity and cost. Adds differentiator without being on critical path.

**Delivers:**
- LLM integration (Anthropic Claude)
- Document summarization before embedding
- Summary caching in SQLite (with content hash)
- Cost management (batch requests, cache hits)
- Optional summary in search results

**Uses stack:**
- anthropic SDK for Claude API
- Pydantic for response validation

**Addresses features:**
- LLM-generated summaries (differentiator)
- Agent-optimized output (summaries enable zero-fetch understanding)

**Avoids pitfalls:**
- Anti-Pattern 3: Summarize before embedding, don't embed full docs
- Cost explosion: Cache summaries, only regenerate on content change

**Research flags:** LOW — standard LLM API integration pattern

### Phase 5: Incremental Sync
**Rationale:** After full indexing works, add efficiency for ongoing updates. Changes API is well-documented but has token expiration edge cases. Depends on all prior phases working.

**Delivers:**
- Changes API integration with pageToken storage
- Incremental crawl command (update only changed files)
- Token expiration handling (graceful fallback to full crawl)
- Change detection (new, modified, deleted files)
- Automatic processing of changed files

**Addresses features:**
- Incremental sync (differentiator, efficiency)

**Avoids pitfalls:**
- Pitfall 2: Proper delta sync prevents stale embeddings
- Anti-Pattern 5: Full re-index on change eliminated

**Research flags:** LOW — Changes API well-documented, pattern is standard

### Phase 6: Hybrid Search & Polish
**Rationale:** Once semantic search works, add keyword precision via BM25. Combines best of both approaches. Includes production hardening.

**Delivers:**
- BM25 text indexing alongside vectors
- Reciprocal Rank Fusion (RRF) for result merging
- Shared drive support
- Path-scoped indexing and search
- Error handling and retry logic improvements
- Monitoring and observability

**Addresses features:**
- Hybrid search (differentiator)
- Shared drive support (enterprise table stakes)
- Path-scoped indexing (differentiator)

**Avoids pitfalls:**
- Production hardening addresses all medium-priority pitfalls
- Shared drive permission differences handled correctly

**Research flags:** MEDIUM — RRF implementation has nuances, shared drives have API differences

### Phase Ordering Rationale

**Dependency-driven order:**
- Phases 1-2-3 are sequential dependencies: crawl → process → search
- Phase 4 (summarization) can happen in parallel with Phase 5 once Phase 2 is complete
- Phase 6 requires Phase 3 working for hybrid search integration

**Security-first approach:**
- Permission model designed in Phase 1 (foundational)
- Permission filtering implemented in Phase 3 (security-critical)
- Service account security addressed in Phase 1 (Pitfall 6)

**Complexity management:**
- Two-phase indexing (Phase 1-2) prevents architectural mistakes
- LLM summarization deferred to Phase 4 (not on critical path)
- Incremental sync deferred to Phase 5 (optimization, not requirement)

**Pitfall prevention:**
- Critical pitfalls (1, 3, 6) addressed in Phases 1-3
- Medium pitfalls (2, 4, 5) addressed in Phases 4-6
- Architecture patterns prevent anti-patterns by design

### Research Flags

**Phases needing deeper research during planning:**
- **Phase 2 (Content Processing):** PDF/DOCX extraction libraries have tradeoffs. May need quick research on pypdf vs pdfplumber vs docling for quality/performance.
- **Phase 3 (Permission Filtering):** Complex logic for group expansion, domain permissions, "anyone with link", inherited vs explicit. Consider targeted research on permission edge cases.
- **Phase 6 (Hybrid Search):** RRF implementation details and ChromaDB BM25 support need verification. May need quick research on hybrid search patterns.

**Phases with standard patterns (skip research-phase):**
- **Phase 1 (Core Indexing):** Google Drive API patterns well-documented, rate limiting is standard
- **Phase 4 (LLM Summarization):** Standard LLM API integration, Anthropic SDK handles details
- **Phase 5 (Incremental Sync):** Changes API well-documented in official docs

**Overall research confidence:** HIGH for Phases 1-5, MEDIUM for Phase 6 hybrid search details.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | All technologies verified on PyPI with recent releases (Jan 2026). Official Google libraries, established ecosystem. Version compatibility confirmed. |
| Features | MEDIUM | Table stakes verified via official docs and competitor analysis. Differentiators based on enterprise search patterns and agent requirements. Anti-features from community experience. |
| Architecture | HIGH | Two-phase indexing and permission filtering patterns verified in production systems (Azure AI Search, AWS Bedrock). Component separation follows standard Python project structure. |
| Pitfalls | HIGH | Critical pitfalls sourced from official Google documentation (rate limits, permissions, DWD). Token expiration and embedding mismatch from community post-mortems. |

**Overall confidence:** HIGH

The research combines official documentation (Google APIs, library docs) with verified community patterns (Simon Willison, production RAG systems) and competitor analysis (SemTools, Semantra, grepai). Architecture patterns match enterprise search implementations. Stack choices are current (all packages updated in Jan 2026). Permission filtering and rate limiting patterns are from official Google docs.

### Gaps to Address

**During planning:**
- **Permission filtering test coverage**: Need comprehensive edge case testing (user removed from group, file moved, inheritance changes). Consider integration tests against actual Drive API in Phase 3 planning.
- **PDF/DOCX extraction quality**: Multiple libraries available (pypdf, pdfplumber, docling). May need quality testing with real documents in Phase 2 to pick best option.
- **Embedding model selection validation**: nomic-embed-text-v1.5 is research recommendation but may need validation against actual Drive content for accuracy. Consider small-scale testing in Phase 2.

**During execution:**
- **Permission staleness acceptable window**: Research indicates query-time filtering with cached permissions, but doesn't specify refresh interval. Determine acceptable staleness (hourly? daily?) based on enterprise requirements.
- **LLM summarization cost modeling**: Claude API costs need real-world cost estimation based on average document lengths. Consider budget constraints in Phase 4.
- **Rate limit quota for specific workspace**: Google quotas can vary by workspace tier. Verify actual quotas for target environment in Phase 1 setup.

**Future consideration:**
- **Cross-encoder reranking value**: Research shows accuracy improvement but needs latency/cost tradeoff analysis. Defer decision to post-launch based on user feedback.
- **Local embedding models**: Research assumes API-based embeddings. If offline/airgapped deployment needed, sentence-transformers can run local models but needs architecture adjustment.

## Sources

### Primary (HIGH confidence)
- **Google Drive API Documentation** — authentication (OAuth, service accounts, DWD), files.list pagination, permissions model, Changes API, rate limits
- **PyPI package pages** — verified versions and release dates for all stack components (google-api-python-client 2.188.0, chromadb 1.4.1, sqlalchemy 2.0.46, etc.)
- **ChromaDB Official Documentation** — collection schema, metadata filtering, persistence patterns
- **sentence-transformers Documentation** — embedding generation, model selection, Python 3.10+ requirement
- **Anthropic SDK Documentation** — Claude API integration, type safety

### Secondary (MEDIUM confidence)
- **Enterprise search patterns** — Azure AI Search document-level access control, AWS Bedrock metadata filtering (permission filtering patterns)
- **RAG architecture guides** — LlamaIndex document summary index, Milvus semantic search architecture (two-phase indexing)
- **Community tutorials** — Simon Willison Google OAuth CLI patterns, packaging.python.org src layout (project structure)
- **Competitor analysis** — SemTools (LlamaIndex), Semantra, grepai (feature landscape validation)
- **Vector database comparisons** — liquidmetal.ai comparison, bentoml.com embedding model benchmarks (stack alternatives)

### Tertiary (LOW confidence - validated where possible)
- **Community blog posts** — Token expiration troubleshooting (nango.dev), chunking strategies (stackoverflow blog), RAG pitfalls (nb-data.com)
- **Security analysis** — Palo Alto Unit 42 on DWD risks (service account security)
- **Performance claims** — ChromaDB 2025 Rust rewrite 4x performance (from GitHub, not benchmarked)

---
*Research completed: 2026-02-01*
*Ready for roadmap: YES*
