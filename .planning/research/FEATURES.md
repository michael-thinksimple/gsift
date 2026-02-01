# Feature Research

**Domain:** Google Drive semantic search CLI for AI agents ("sift")
**Researched:** 2026-02-01
**Confidence:** MEDIUM (based on WebSearch + official docs verification)

## Feature Landscape

### Table Stakes (Users Expect These)

Features users assume exist. Missing these = product feels incomplete.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **OAuth authentication** | Users must log in securely via standard Google OAuth flow | MEDIUM | Standard pattern; use google-auth libraries. CLI must handle browser redirect flow. |
| **Service account indexing** | Service accounts are standard for server-side Drive access | LOW | Well-documented in Google APIs. Needed for background indexing without user interaction. |
| **Basic metadata capture** | Name, mimeType, modifiedTime, size, parents are fundamental | LOW | Direct from Drive API files.list response. |
| **Permission-filtered results** | Search results must only show files user can access | HIGH | Critical security requirement. Must map service account's indexed permissions to OAuth user's access. |
| **File type support (Docs, Sheets, PDF, DOCX)** | These are the dominant Drive file types | MEDIUM | Google native formats easy (export as text); PDFs/DOCX require extraction libraries (Tika, textract). |
| **Full-text content indexing** | Users expect to search file contents, not just names | MEDIUM | Export content for indexing. Requires content extraction per file type. |
| **JSON output format** | LLM/agent consumers need structured, parseable output | LOW | Use `--json` flag pattern per CLI conventions. Include consistent schema. |
| **Keyword/text search** | Basic exact match search is table stakes for any search tool | LOW | BM25 or simple text matching in vector DB or separate index. |
| **Pagination support** | Large result sets must be pageable | LOW | Standard `--limit` and `--offset` or cursor-based approach. |
| **Exit codes for errors** | Scripts/agents need deterministic error handling | LOW | Non-zero exit on failure, structured error in stderr. |

### Differentiators (Competitive Advantage)

Features that set the product apart. Not required, but valuable.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Semantic/vector search** | Find files by meaning, not keywords - core value proposition for AI agents | HIGH | Requires embedding generation, vector DB (Qdrant, Chroma, pgvector). This is the product's raison d'etre. |
| **LLM-generated summaries** | Pre-computed summaries enable agents to understand file relevance without full content | HIGH | Batch process via LLM (GPT-4, Claude, Gemini). Cache results. Careful cost management. |
| **Hybrid search (BM25 + vector)** | Combines exact keyword precision with semantic understanding | MEDIUM | RRF (Reciprocal Rank Fusion) to merge rankings. Best-in-class search pattern for 2026. |
| **Incremental sync** | Only index changed files after initial sync - massive efficiency gain | HIGH | Use Drive Changes API with pageToken. Must handle permission changes, moves, deletes. |
| **Agent-optimized JSON schema** | Output designed for LLM consumption: structured, predictable, actionable | LOW | Include file ID, path, summary, relevance score, direct download URL. Avoid verbose metadata. |
| **Path-scoped indexing** | Index specific folders, not entire Drive | MEDIUM | Filter by folder path during crawl. Common enterprise pattern. |
| **Folder-scoped search** | Search within specific folder hierarchies | LOW | Filter parameter on search query. Agents often need context-bounded results. |
| **Relevance scoring** | Show confidence/distance scores with results | LOW | Vector DB provides this naturally. Essential for agents to rank options. |
| **Query suggestions/autocomplete** | Help users refine queries based on indexed content | MEDIUM | Requires analysis of indexed terms. Defer to v2. |
| **Reranking with cross-encoder** | Second-pass ranking for higher precision | HIGH | Significant accuracy boost but adds latency. Optional enhancement. |
| **Shared drive support** | Access team/shared drives, not just My Drive | MEDIUM | Different API calls, separate change logs per shared drive. Enterprise requirement. |

### Anti-Features (Commonly Requested, Often Problematic)

Features that seem good but create problems.

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| **Real-time sync** | "I want instant updates" | Massive complexity, rate limiting, webhook management overhead. Drive Changes API has latency anyway. | Scheduled incremental sync (hourly/daily) with manual refresh option. |
| **Full Drive index by default** | "Index everything" | Slow initial index, huge storage, includes trash/irrelevant files. API quota exhaustion. | Path-scoped indexing with explicit folder selection. |
| **Interactive TUI mode** | "Make it user-friendly" | Target is AI agents, not humans. TUI adds complexity without value for LLM consumers. | Focus on JSON output + excellent help text. Human wrapper can be separate tool. |
| **Built-in chat/RAG interface** | "Ask questions about my files" | Scope creep - this is a search/indexing tool, not a RAG application. | Return search results; let calling agent handle RAG. |
| **PDF OCR for scanned docs** | "Some PDFs are images" | OCR is slow, expensive, error-prone, and massively increases complexity | Document the limitation; recommend Google's built-in OCR (open in Docs) as preprocessing. |
| **Custom embedding model selection** | "Let me choose my embedding model" | Increases testing surface, user confusion, index incompatibility. | Pick one good default (text-embedding-3-small or similar), document it. |
| **Multi-account support in single index** | "Index multiple drives together" | Permission model becomes impossible - which user sees which files? | One index per service account scope. Agents can query multiple indexes. |
| **File content caching/download** | "Store the actual files locally" | Storage explosion, staleness, sync complexity, security concerns. | Index metadata + embeddings only. Provide download URL for on-demand access. |
| **Web UI dashboard** | "Visualize my indexed files" | Scope creep, maintenance burden, security surface. | CLI-only for MVP. Log stats to JSON for external dashboards. |
| **Complex ACL simulation** | "Mirror exact Drive permission logic" | Drive ACLs are complex (inherited, expansive access, shared drive rules). Full simulation is fragile. | Store permission snapshots at index time; re-check live permissions on critical operations. |

## Feature Dependencies

```
[OAuth CLI Auth]
    |
    +--requires--> [Permission Filtering]

[Service Account Indexing]
    |
    +--requires--> [Metadata Capture]
    |                   |
    |                   +--requires--> [Full-text Extraction]
    |                                       |
    |                                       +--requires--> [LLM Summarization]
    |                                       |
    |                                       +--requires--> [Embedding Generation]
    |                                                           |
    |                                                           +--requires--> [Vector DB Storage]
    |                                                                               |
    |                                                                               +--enables--> [Semantic Search]
    |
    +--enables--> [Incremental Sync] (after initial full sync)

[Vector DB Storage]
    |
    +--enables--> [Keyword Search (BM25)]
    |
    +--enables--> [Semantic Search]
    |
    +--combined--> [Hybrid Search]

[Permission Capture (during indexing)]
    |
    +--enables--> [Permission Filtering (during search)]

[JSON Output Schema]
    |
    +--enhances--> [All Search Commands]
```

### Dependency Notes

- **Permission Filtering requires Permission Capture:** Must store who has access to each file during indexing so search can filter by requesting user's access.
- **Semantic Search requires Embeddings + Vector DB:** Cannot do meaning-based search without vector infrastructure.
- **Hybrid Search requires both BM25 and Vector indexes:** Must maintain parallel indexes or use vector DB with hybrid capability (Qdrant, Weaviate).
- **Incremental Sync requires initial Full Sync:** Must establish baseline and store change token before incremental updates work.
- **LLM Summarization requires Full-text Extraction:** Cannot summarize without content.

## MVP Definition

### Launch With (v1)

Minimum viable product - what's needed to validate the concept.

- [x] **Service account indexing of specified paths** - Core indexing capability
- [x] **Metadata capture (name, mimeType, modifiedTime, parents, size)** - Basic file info
- [x] **Permission capture during indexing** - Required for access control
- [x] **Content extraction for Google Docs/Sheets/Slides** - Native format support
- [x] **Embedding generation and vector storage** - Enables semantic search
- [x] **OAuth CLI authentication for search** - User identity for filtering
- [x] **Permission-filtered semantic search** - Core product value
- [x] **JSON output with file ID, name, path, relevance score** - Agent-consumable results
- [x] **Basic CLI (index, search, status commands)** - Minimal interface

### Add After Validation (v1.x)

Features to add once core is working.

- [ ] **LLM-generated summaries** - Add when indexing pipeline stable; high value but expensive
- [ ] **Incremental sync via Changes API** - Add when full sync proves slow for users
- [ ] **Hybrid search (BM25 + vector)** - Add when users report keyword precision issues
- [ ] **PDF and DOCX content extraction** - Add when users need non-Google format support
- [ ] **Shared drive support** - Add when enterprise users request
- [ ] **Folder-scoped search filtering** - Add when agents need bounded context

### Future Consideration (v2+)

Features to defer until product-market fit is established.

- [ ] **Cross-encoder reranking** - High effort, marginal gains until search is heavy
- [ ] **Query suggestions** - Nice-to-have after core search is solid
- [ ] **Multi-account orchestration** - Complex, wait for demand
- [ ] **Configurable embedding models** - Pick good default, don't fragment

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Service account indexing | HIGH | LOW | P1 |
| Metadata capture | HIGH | LOW | P1 |
| Permission capture | HIGH | MEDIUM | P1 |
| Semantic search | HIGH | HIGH | P1 |
| OAuth authentication | HIGH | MEDIUM | P1 |
| Permission filtering | HIGH | HIGH | P1 |
| JSON output | HIGH | LOW | P1 |
| Content extraction (native formats) | MEDIUM | MEDIUM | P1 |
| Incremental sync | HIGH | HIGH | P2 |
| LLM summaries | HIGH | HIGH | P2 |
| Hybrid search | MEDIUM | MEDIUM | P2 |
| PDF/DOCX extraction | MEDIUM | MEDIUM | P2 |
| Shared drives | MEDIUM | MEDIUM | P2 |
| Folder-scoped search | MEDIUM | LOW | P2 |
| Reranking | LOW | HIGH | P3 |
| Query suggestions | LOW | MEDIUM | P3 |

**Priority key:**
- P1: Must have for launch (MVP)
- P2: Should have, add when possible (v1.x)
- P3: Nice to have, future consideration (v2+)

## Competitor Feature Analysis

| Feature | SemTools (LlamaIndex) | Semantra | grepai | Native Drive Search | Our Approach (sift) |
|---------|----------------------|----------|--------|---------------------|---------------------|
| Semantic search | Yes (model2vec) | Yes (OpenAI/local) | Yes | No | Yes (OpenAI embeddings) |
| Document parsing | PDF, DOCX via LlamaParse | PDF, TXT, MD | Code only | Native formats | Google native + common formats |
| Permission awareness | No | No | No | Yes (native) | Yes (indexed + runtime filtered) |
| JSON output | Yes (text-focused) | Web UI only | Yes (MCP) | No | Yes (agent-optimized schema) |
| Incremental sync | No | No (re-embed) | Yes (file watch) | N/A | Yes (Changes API) |
| LLM summaries | No | No (explicitly avoided) | No | No | Yes (key differentiator) |
| CLI-native | Yes | Python CLI + web | Yes | No (web only) | Yes |
| Google Drive integration | No | Local files only | No | Native | Yes (primary target) |
| Hybrid search | No | No | No | Keyword only | Yes (BM25 + vector) |

### Key Insights from Competitors

1. **SemTools** - Good CLI patterns (stdin/stdout, Unix philosophy), uses Rust for performance. We can learn from their command structure.
2. **Semantra** - Explicitly avoids generative AI; focuses on source truth. Valid philosophy but we're targeting AI agents who benefit from summaries.
3. **grepai** - Agent-focused (MCP server, JSON output). Good validation of our direction. Code-specific though.
4. **Native Drive Search** - Has permission awareness but no semantic search. This is the gap we fill.

## Agent-Specific Output Requirements

Since this tool is built for AI agent consumption, output schema should include:

```json
{
  "results": [
    {
      "file_id": "abc123",
      "name": "Q4 Report.docx",
      "path": "/Finance/Reports/Q4 Report.docx",
      "mime_type": "application/vnd.google-apps.document",
      "modified_time": "2026-01-15T10:30:00Z",
      "relevance_score": 0.89,
      "summary": "Quarterly financial summary showing 15% YoY revenue growth...",
      "web_view_link": "https://docs.google.com/document/d/abc123/edit",
      "download_url": "https://www.googleapis.com/drive/v3/files/abc123?alt=media",
      "matched_content": "...revenue increased by 15% compared to..."
    }
  ],
  "query": "quarterly financial performance",
  "total_results": 42,
  "returned_results": 10,
  "has_more": true,
  "next_cursor": "eyJvZmZzZXQiOjEwfQ=="
}
```

**Design principles for agent output:**
- Always include `file_id` - agents need stable identifiers
- Include direct action URLs (view, download)
- Provide `relevance_score` for agent decision-making
- Include `summary` when available (enables zero-fetch understanding)
- Use cursor-based pagination for large result sets
- Keep schema flat and predictable (no deeply nested structures)

## Sources

### Official Documentation (HIGH confidence)
- [Google Drive API - Share files and permissions](https://developers.google.com/workspace/drive/api/guides/manage-sharing)
- [Google Drive API - Permissions REST resource](https://developers.google.com/workspace/drive/api/reference/rest/v3/permissions)
- [Google Drive API - Search for files](https://developers.google.com/workspace/drive/api/guides/search-files)
- [Google Drive API - Track changes](https://developers.google.com/workspace/drive/api/guides/about-changes)
- [Google Drive API - Roles and permissions](https://developers.google.com/workspace/drive/api/guides/ref-roles)
- [Command Line Interface Guidelines](https://clig.dev/)

### Verified WebSearch (MEDIUM confidence)
- [Enterprise Search Software 2026 - GoSearch](https://www.gosearch.ai/blog/enterprise-search-software-2026/)
- [AI Enterprise Search Features - Slack](https://slack.com/blog/productivity/ai-enterprise-search-top-features-and-tools-in-2025)
- [Vector DBs in 2026 - Medium](https://techpreneurr.medium.com/vector-dbs-in-2026-the-definitive-setup-for-acid-semantic-search-postgres-pinecone-pattern-516f591d1602)
- [Hybrid Search Recipes - Medium](https://medium.com/@connect.hashblock/7-hybrid-search-recipes-bm25-vectors-without-lag-467189542bf0)
- [Elastic Connectors - Incremental Syncs](https://www.elastic.co/search-labs/blog/elastic-connectors-performance-impact-of-incremental-syncs)
- [Agent-Friendly CLI Tools](https://slavakurilyak.com/posts/agent-friendly-cli-tools/)
- [Google Drive Search Issues - Guru](https://www.getguru.com/reference/google-drive-search)
- [SemTools - GitHub](https://github.com/run-llama/semtools)
- [Semantra - GitHub](https://github.com/freedmand/semantra)
- [grepai](https://yoanbernabeu.github.io/grepai/)

### Unverified WebSearch (LOW confidence - validate before implementation)
- PDF/DOCX extraction complexity claims
- Specific embedding model performance comparisons
- Cross-encoder reranking improvement percentages

---
*Feature research for: Google Drive semantic search CLI ("sift")*
*Researched: 2026-02-01*
