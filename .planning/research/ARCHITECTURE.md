# Architecture Research: Permission-Aware Semantic Search for Google Drive

**Domain:** Google Drive semantic search CLI for AI agents
**Researched:** 2026-02-01
**Confidence:** HIGH

## System Overview

```
                              ┌─────────────────────────────────────────────────────────────┐
                              │                     INDEXING (Offline)                       │
                              │                  Service Account + DWD                       │
                              ├─────────────────────────────────────────────────────────────┤
                              │                                                              │
                              │   ┌──────────┐    ┌──────────────┐    ┌──────────────────┐  │
                              │   │  Crawl   │ →  │   Metadata   │ →  │     Process      │  │
                              │   │ Command  │    │    Store     │    │     Command      │  │
                              │   └──────────┘    │   (SQLite)   │    └────────┬─────────┘  │
                              │        │          └──────────────┘             │            │
                              │        ↓                                       ↓            │
                              │   Drive API               ┌────────────────────────────┐   │
                              │   files.list              │      File Processor        │   │
                              │   + permissions           │  ┌──────┐ ┌──────┐ ┌─────┐ │   │
                              │                           │  │ PDF  │ │ DOCX │ │ TXT │ │   │
                              │                           │  └──────┘ └──────┘ └─────┘ │   │
                              │                           └────────────┬───────────────┘   │
                              │                                        ↓                   │
                              │                           ┌────────────────────────────┐   │
                              │                           │    LLM Summarizer          │   │
                              │                           │    (Extract key content)   │   │
                              │                           └────────────┬───────────────┘   │
                              │                                        ↓                   │
                              │                           ┌────────────────────────────┐   │
                              │                           │    Embedding Generator     │   │
                              │                           └────────────┬───────────────┘   │
                              │                                        ↓                   │
                              │                           ┌────────────────────────────┐   │
                              │                           │    Vector Store            │   │
                              │                           │    (ChromaDB)              │   │
                              │                           └────────────────────────────┘   │
                              └─────────────────────────────────────────────────────────────┘

                              ┌─────────────────────────────────────────────────────────────┐
                              │                     SEARCH (Runtime)                         │
                              │                     OAuth User Context                       │
                              ├─────────────────────────────────────────────────────────────┤
                              │                                                              │
                              │   ┌──────────┐    ┌──────────────┐    ┌──────────────────┐  │
                              │   │  Search  │ →  │   Embed      │ →  │  Vector Search   │  │
                              │   │ Command  │    │   Query      │    │  (ChromaDB)      │  │
                              │   └──────────┘    └──────────────┘    └────────┬─────────┘  │
                              │        │                                       │            │
                              │        │                                       ↓            │
                              │   User OAuth    ┌──────────────────────────────────────┐   │
                              │   Token         │        Permission Filter             │   │
                              │        │        │   user_email IN doc.permissions      │   │
                              │        │        └────────────────┬─────────────────────┘   │
                              │        ↓                         ↓                         │
                              │   Get User      ┌──────────────────────────────────────┐   │
                              │   Groups        │         Result Ranker                │   │
                              │                 └────────────────┬─────────────────────┘   │
                              │                                  ↓                         │
                              │                 ┌──────────────────────────────────────┐   │
                              │                 │       JSON Output (AI-friendly)      │   │
                              │                 └──────────────────────────────────────┘   │
                              └─────────────────────────────────────────────────────────────┘
```

## Component Responsibilities

| Component | Responsibility | Communicates With |
|-----------|----------------|-------------------|
| **CLI Shell** | Parse commands, route to handlers, manage auth contexts | All command handlers |
| **Crawl Command** | Traverse Drive folders, collect file metadata + permissions | Drive API, Metadata Store |
| **Metadata Store (SQLite)** | Persist file metadata, permissions, processing state | Crawl, Process, Search |
| **Process Command** | Orchestrate download, extraction, summarization, embedding | Metadata Store, File Processors, LLM, Vector Store |
| **File Processors** | Extract text from PDF, DOCX, TXT, etc. | Process Command |
| **LLM Summarizer** | Generate concise summaries for embedding | Process Command |
| **Embedding Generator** | Convert text to vectors | Process Command, Vector Store |
| **Vector Store (ChromaDB)** | Store embeddings with metadata for similarity search | Process, Search |
| **Search Command** | Query vectors, filter by permissions, return results | Vector Store, Metadata Store, Permission Filter |
| **Permission Filter** | Validate user access against stored permissions | Search Command, User Auth |

## Recommended Project Structure

```
sift/
├── src/
│   └── sift/
│       ├── __init__.py
│       ├── cli/                    # CLI layer
│       │   ├── __init__.py
│       │   ├── main.py             # Entry point, command routing
│       │   ├── crawl.py            # crawl command handler
│       │   ├── process.py          # process command handler
│       │   ├── search.py           # search command handler
│       │   └── auth.py             # auth management commands
│       ├── core/                   # Business logic
│       │   ├── __init__.py
│       │   ├── crawler.py          # Drive traversal logic
│       │   ├── processor.py        # Processing orchestration
│       │   ├── searcher.py         # Search orchestration
│       │   └── permissions.py      # Permission resolution
│       ├── extractors/             # File type handlers
│       │   ├── __init__.py
│       │   ├── base.py             # Extractor interface
│       │   ├── pdf.py              # PDF extraction
│       │   ├── docx.py             # DOCX extraction
│       │   ├── text.py             # Plain text
│       │   └── registry.py         # Extractor selection by MIME type
│       ├── llm/                    # LLM integration
│       │   ├── __init__.py
│       │   ├── summarizer.py       # Summary generation
│       │   └── embedder.py         # Embedding generation
│       ├── storage/                # Data persistence
│       │   ├── __init__.py
│       │   ├── metadata.py         # SQLite metadata store
│       │   ├── vectors.py          # ChromaDB wrapper
│       │   └── models.py           # Data models / schemas
│       ├── auth/                   # Authentication
│       │   ├── __init__.py
│       │   ├── service_account.py  # Service account + DWD
│       │   └── oauth.py            # OAuth for search users
│       └── drive/                  # Google Drive API
│           ├── __init__.py
│           ├── client.py           # API client wrapper
│           ├── files.py            # File operations
│           └── permissions.py      # Permission queries
├── tests/
├── pyproject.toml
└── README.md
```

### Structure Rationale

- **cli/**: Thin layer for argument parsing and output formatting. Delegates to core.
- **core/**: Business logic independent of CLI framework. Testable in isolation.
- **extractors/**: Plugin-style architecture for file types. Easy to add new formats.
- **llm/**: Abstracted LLM operations. Swap providers without changing business logic.
- **storage/**: Database operations isolated. SQLite for metadata, ChromaDB for vectors.
- **auth/**: Separate auth concerns. Service account for indexing, OAuth for search.
- **drive/**: Google Drive API wrapper. Encapsulates API details from business logic.

## Architectural Patterns

### Pattern 1: Two-Phase Indexing (Crawl then Process)

**What:** Separate metadata collection from content processing.

**When to use:** Always for this domain. Crawling is fast and cheap (API calls only), processing is slow and expensive (downloads, LLM calls, embeddings).

**Trade-offs:**
- Pro: Can crawl 10K files in minutes, process incrementally over time
- Pro: Resume processing after failures without re-crawling
- Pro: Prioritize which files to process based on metadata
- Con: Slightly more complex state management

**Example:**
```python
# Phase 1: Crawl - fast, API-only
class Crawler:
    def crawl(self, folder_id: str) -> int:
        """Traverse folder, store metadata. Returns file count."""
        for file in self.drive.list_files(folder_id):
            self.metadata_store.upsert_file(
                file_id=file.id,
                name=file.name,
                mime_type=file.mimeType,
                permissions=file.permissions,
                status="pending"
            )
        return count

# Phase 2: Process - slow, resource-intensive
class Processor:
    def process_pending(self, limit: int = 100) -> int:
        """Process files marked as pending. Returns processed count."""
        for file in self.metadata_store.get_pending(limit):
            content = self.drive.download(file.file_id)
            text = self.extractor.extract(content, file.mime_type)
            summary = self.llm.summarize(text)
            embedding = self.embedder.embed(summary)
            self.vector_store.add(file.file_id, embedding, metadata={...})
            self.metadata_store.mark_processed(file.file_id)
```

### Pattern 2: Permission Metadata for Query-Time Filtering

**What:** Store flattened permission lists with each document, filter during vector search.

**When to use:** When permission checks must happen at query time against user context.

**Trade-offs:**
- Pro: Fast permission filtering (metadata filter on vector DB)
- Pro: No runtime API calls to Drive for permission checks
- Con: Permissions can become stale (need periodic refresh)
- Con: Group expansion at index time increases storage

**Example:**
```python
# At index time: flatten and store permissions
def extract_permission_set(permissions: List[Permission]) -> Set[str]:
    """Extract all email addresses with access."""
    allowed = set()
    for perm in permissions:
        if perm.type == "user":
            allowed.add(perm.emailAddress)
        elif perm.type == "group":
            # Expand group to members (cached)
            allowed.update(self.directory.get_group_members(perm.emailAddress))
        elif perm.type == "domain":
            allowed.add(f"domain:{perm.domain}")
        elif perm.type == "anyone":
            allowed.add("anyone")
    return allowed

# At query time: filter by user context
def search(self, query: str, user_email: str, user_groups: List[str]) -> List[Result]:
    # Build permission filter
    user_identifiers = {user_email, "anyone"}
    user_identifiers.update(user_groups)
    user_identifiers.add(f"domain:{user_email.split('@')[1]}")

    # ChromaDB metadata filter
    results = self.vector_store.query(
        query_embedding=self.embedder.embed(query),
        where={"$or": [
            {"permissions": {"$contains": id}} for id in user_identifiers
        ]},
        n_results=20
    )
    return results
```

### Pattern 3: Extractor Registry

**What:** Registry pattern for file type handlers. Select extractor by MIME type.

**When to use:** When supporting multiple file formats with different extraction logic.

**Trade-offs:**
- Pro: Easy to add new file types without modifying core logic
- Pro: Clean separation of extraction concerns
- Con: Slight indirection

**Example:**
```python
class ExtractorRegistry:
    _extractors: Dict[str, BaseExtractor] = {}

    @classmethod
    def register(cls, mime_type: str, extractor: BaseExtractor):
        cls._extractors[mime_type] = extractor

    @classmethod
    def get(cls, mime_type: str) -> Optional[BaseExtractor]:
        return cls._extractors.get(mime_type)

# Registration
ExtractorRegistry.register("application/pdf", PDFExtractor())
ExtractorRegistry.register("application/vnd.openxmlformats-officedocument.wordprocessingml.document", DocxExtractor())
ExtractorRegistry.register("text/plain", TextExtractor())

# Usage
extractor = ExtractorRegistry.get(file.mime_type)
if extractor:
    text = extractor.extract(content)
```

### Pattern 4: Incremental Sync with Change Tokens

**What:** Use Google Drive's changes API to detect modified files since last sync.

**When to use:** For efficient re-indexing after initial crawl.

**Trade-offs:**
- Pro: Only process changed files, not entire corpus
- Pro: Near real-time index freshness possible
- Con: Need to handle token expiration (requires full re-crawl)

**Example:**
```python
class IncrementalCrawler:
    def sync(self) -> int:
        """Sync changes since last crawl. Returns change count."""
        token = self.metadata_store.get_change_token()

        if token is None:
            # First run: full crawl
            return self.full_crawl()

        changes = []
        page_token = token
        while page_token:
            response = self.drive.changes.list(pageToken=page_token)
            changes.extend(response.changes)
            page_token = response.nextPageToken
            if response.newStartPageToken:
                # Save for next sync
                self.metadata_store.set_change_token(response.newStartPageToken)

        for change in changes:
            if change.removed:
                self.metadata_store.mark_deleted(change.fileId)
                self.vector_store.delete(change.fileId)
            else:
                self.metadata_store.upsert_file(change.file)
                self.metadata_store.mark_pending(change.fileId)

        return len(changes)
```

## Data Flow

### Indexing Flow (Offline)

```
1. CRAWL PHASE
   ┌─────────────────┐
   │ sift crawl      │
   │ /path/to/folder │
   └────────┬────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ Service Account authenticates via Domain-Wide Delegation   │
   │ Impersonates admin user to access all files                │
   └────────┬───────────────────────────────────────────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ Drive API: files.list with permissions                     │
   │ - Recursively traverse folder                              │
   │ - Capture: id, name, mimeType, modifiedTime, permissions   │
   └────────┬───────────────────────────────────────────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ SQLite: Store metadata                                      │
   │ - files table: id, name, mime_type, path, modified_time    │
   │ - permissions table: file_id, type, email, role            │
   │ - status table: file_id, status (pending/processed/error)  │
   └────────────────────────────────────────────────────────────┘

2. PROCESS PHASE
   ┌─────────────────────┐
   │ sift process        │
   │ --limit 100         │
   └────────┬────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ SQLite: Get pending files ordered by priority              │
   └────────┬───────────────────────────────────────────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ Drive API: Download file content                           │
   │ - Binary for PDFs, DOCX                                    │
   │ - Export for Google Docs → text/plain or application/pdf   │
   └────────┬───────────────────────────────────────────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ Extractor: Extract text by MIME type                       │
   │ - PDF: pypdf, pdfplumber, or docling                       │
   │ - DOCX: python-docx                                        │
   │ - TXT: direct read                                         │
   └────────┬───────────────────────────────────────────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ LLM: Generate summary                                       │
   │ - Input: extracted text (chunked if needed)                │
   │ - Output: concise summary for embedding                    │
   └────────┬───────────────────────────────────────────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ Embedder: Generate vector                                   │
   │ - Input: summary text                                       │
   │ - Output: dense vector (e.g., 1536 dimensions)             │
   └────────┬───────────────────────────────────────────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ ChromaDB: Store embedding with metadata                     │
   │ - id: file_id                                               │
   │ - embedding: vector                                         │
   │ - metadata: name, path, permissions[], summary              │
   └────────┬───────────────────────────────────────────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ SQLite: Mark file as processed                              │
   └────────────────────────────────────────────────────────────┘
```

### Search Flow (Runtime)

```
   ┌────────────────────────────────────────┐
   │ sift search "quarterly budget report"  │
   └────────┬───────────────────────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ OAuth: Authenticate user                                    │
   │ - Browser flow with PKCE                                    │
   │ - Cache token locally                                       │
   │ - Get user email from token                                 │
   └────────┬───────────────────────────────────────────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ Directory API: Get user's group memberships                 │
   │ - Cache for session                                         │
   │ - Extract domain from email                                 │
   └────────┬───────────────────────────────────────────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ Embedder: Convert query to vector                           │
   └────────┬───────────────────────────────────────────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ ChromaDB: Similarity search with permission filter          │
   │ - Query by embedding similarity                             │
   │ - Filter: permissions contains user_email OR group OR domain│
   │ - Return top K results                                      │
   └────────┬───────────────────────────────────────────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ Enrichment: Add file details from SQLite                    │
   │ - Full path, last modified, direct Drive URL               │
   └────────┬───────────────────────────────────────────────────┘
            │
            ↓
   ┌────────────────────────────────────────────────────────────┐
   │ Output: JSON for AI agent consumption                       │
   │ {                                                           │
   │   "results": [                                              │
   │     {                                                       │
   │       "file_id": "abc123",                                  │
   │       "name": "Q3 Budget Report.pdf",                       │
   │       "path": "/Finance/Reports/2025/",                     │
   │       "summary": "Quarterly financial report...",           │
   │       "score": 0.92,                                        │
   │       "url": "https://drive.google.com/file/d/abc123"       │
   │     }                                                       │
   │   ]                                                         │
   │ }                                                           │
   └────────────────────────────────────────────────────────────┘
```

## Storage Schema

### SQLite Metadata Store

```sql
-- Core file metadata
CREATE TABLE files (
    file_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    path TEXT NOT NULL,               -- Reconstructed folder path
    parent_id TEXT,                    -- Parent folder ID
    size_bytes INTEGER,
    created_time TEXT,                 -- ISO timestamp
    modified_time TEXT,                -- ISO timestamp
    md5_checksum TEXT,                 -- For change detection
    drive_url TEXT,                    -- Direct link
    indexed_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Flattened permissions for each file
CREATE TABLE permissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id TEXT NOT NULL,
    permission_id TEXT NOT NULL,       -- Drive permission ID
    type TEXT NOT NULL,                -- user, group, domain, anyone
    role TEXT NOT NULL,                -- owner, organizer, writer, commenter, reader
    email_address TEXT,                -- For user/group types
    domain TEXT,                       -- For domain type
    FOREIGN KEY (file_id) REFERENCES files(file_id) ON DELETE CASCADE,
    UNIQUE(file_id, permission_id)
);

-- Processing status tracking
CREATE TABLE processing_status (
    file_id TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',  -- pending, processing, processed, error, skipped
    error_message TEXT,
    attempts INTEGER DEFAULT 0,
    last_attempt TEXT,
    processed_at TEXT,
    FOREIGN KEY (file_id) REFERENCES files(file_id) ON DELETE CASCADE
);

-- Sync state for incremental updates
CREATE TABLE sync_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
-- Keys: 'change_token', 'last_full_crawl', 'last_sync'

-- Indexes for common queries
CREATE INDEX idx_files_parent ON files(parent_id);
CREATE INDEX idx_files_mime ON files(mime_type);
CREATE INDEX idx_files_modified ON files(modified_time);
CREATE INDEX idx_permissions_file ON permissions(file_id);
CREATE INDEX idx_permissions_email ON permissions(email_address);
CREATE INDEX idx_status_pending ON processing_status(status) WHERE status = 'pending';
```

### ChromaDB Vector Store

```python
# Collection schema (conceptual - ChromaDB is schemaless)
collection = chroma_client.create_collection(
    name="sift_documents",
    metadata={"hnsw:space": "cosine"}  # Cosine similarity
)

# Document structure
collection.add(
    ids=["file_id_abc123"],
    embeddings=[[0.1, 0.2, ...]],  # 1536-dim vector
    documents=["Summary text for the document..."],
    metadatas=[{
        "name": "Q3 Budget Report.pdf",
        "path": "/Finance/Reports/2025/",
        "mime_type": "application/pdf",
        "modified_time": "2025-10-15T14:30:00Z",
        "permissions": ["user@domain.com", "finance-team@domain.com", "domain:domain.com"],
        "file_id": "abc123",
        "drive_url": "https://drive.google.com/file/d/abc123"
    }]
)

# Query with permission filtering
results = collection.query(
    query_embeddings=[query_vector],
    n_results=20,
    where={
        "$or": [
            {"permissions": {"$contains": "user@domain.com"}},
            {"permissions": {"$contains": "finance-team@domain.com"}},
            {"permissions": {"$contains": "domain:domain.com"}},
            {"permissions": {"$contains": "anyone"}}
        ]
    }
)
```

## Authentication Architecture

### Dual Auth Model

```
┌─────────────────────────────────────────────────────────────────┐
│                     INDEXING CONTEXT                             │
│                  (Service Account + DWD)                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│   credentials.json (Service Account key)                         │
│            ↓                                                     │
│   Service Account authenticates to Google                        │
│            ↓                                                     │
│   Domain-Wide Delegation: Impersonate admin@domain.com           │
│            ↓                                                     │
│   Access ALL files in domain                                     │
│            ↓                                                     │
│   Scopes:                                                        │
│   - https://www.googleapis.com/auth/drive.readonly              │
│   - https://www.googleapis.com/auth/admin.directory.group.readonly│
│                                                                  │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                      SEARCH CONTEXT                              │
│                     (User OAuth)                                 │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│   sift search "query" → No cached token?                         │
│            ↓                                                     │
│   Launch browser for OAuth (PKCE flow)                           │
│            ↓                                                     │
│   User authenticates with their Google account                   │
│            ↓                                                     │
│   Callback to localhost:PORT with auth code                      │
│            ↓                                                     │
│   Exchange code for tokens                                       │
│            ↓                                                     │
│   Cache tokens at ~/.sift/tokens/{email}.json                    │
│            ↓                                                     │
│   Extract user email from ID token                               │
│            ↓                                                     │
│   Use email for permission filtering                             │
│                                                                  │
│   Scopes (minimal):                                              │
│   - openid (get user identity)                                   │
│   - email (get user email)                                       │
│   - https://www.googleapis.com/auth/admin.directory.group.member.readonly│
│     (optional: for group expansion)                              │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### Token Storage

```
~/.sift/
├── config.yaml              # CLI configuration
├── service-account.json     # Service account key (for indexing)
├── tokens/                  # OAuth tokens (for search)
│   └── user@domain.com.json
└── data/
    ├── metadata.db          # SQLite database
    └── chroma/              # ChromaDB persistent storage
```

## Scaling Considerations

| Scale | Architecture Adjustments |
|-------|--------------------------|
| 0-10K files | Single SQLite + ChromaDB persistent mode. Full crawl in minutes. |
| 10K-100K files | Add batch processing with progress tracking. Consider chunked embedding calls. |
| 100K-1M files | Split processing across multiple workers. Consider PostgreSQL + pgvector. |
| 1M+ files | Distributed architecture. Chroma Cloud or dedicated vector DB cluster. |

### Scaling Priorities

1. **First bottleneck: LLM summarization** - Most expensive operation. Batch requests, cache summaries, consider local models for cost.
2. **Second bottleneck: Embedding generation** - Batch embedding calls (process 100 docs per API call).
3. **Third bottleneck: Vector search latency** - Add metadata pre-filtering, limit result count, consider hybrid search.

## Anti-Patterns

### Anti-Pattern 1: Real-Time Permission Checks

**What people do:** Query Drive API for permissions at search time for each result.

**Why it's wrong:** Adds latency (N API calls per search), rate limiting issues, poor user experience.

**Do this instead:** Store flattened permissions at index time, filter via metadata. Accept slight staleness (refresh periodically).

### Anti-Pattern 2: Processing During Crawl

**What people do:** Download and process files immediately when discovered during crawl.

**Why it's wrong:** Crawl becomes slow and fragile. Single failure stops entire crawl. Can't prioritize which files to process.

**Do this instead:** Two-phase approach. Crawl fast (metadata only), process separately (with retry logic).

### Anti-Pattern 3: Embedding Full Documents

**What people do:** Embed entire document text directly.

**Why it's wrong:** Long documents exceed model context. Irrelevant content dilutes semantic signal. Expensive for large files.

**Do this instead:** Extract key content, generate focused summary, embed the summary.

### Anti-Pattern 4: Single Auth Context

**What people do:** Use service account for both indexing and search.

**Why it's wrong:** No user context for permission filtering. Either everyone sees everything or manual ACL maintenance.

**Do this instead:** Service account for indexing (global access), OAuth for search (user context).

### Anti-Pattern 5: Storing Permissions as Nested JSON

**What people do:** Store raw permission objects as JSON in vector DB metadata.

**Why it's wrong:** Cannot filter efficiently. Must post-process all results.

**Do this instead:** Flatten permissions to list of strings at index time. Use `$contains` filter on array.

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| Google Drive API | REST via google-auth + requests or official client | Rate limits: 12,000 queries/min. Use batch API for efficiency. |
| Google Directory API | REST for group membership lookup | Requires admin SDK scope. Cache group members. |
| LLM Provider | REST API (OpenAI, Anthropic, etc.) | Consider local models for cost. Batch where possible. |
| Embedding Provider | REST API or local model | OpenAI embeddings, sentence-transformers for local. |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| CLI → Core | Function calls | CLI is thin, core does work |
| Core → Storage | Repository pattern | Abstract DB details from business logic |
| Core → Drive | Client wrapper | Encapsulate API details, handle pagination |
| Core → LLM | Service interface | Swap providers without changing logic |

## Build Order (Dependency Chain)

Based on component dependencies, recommended implementation order:

```
Phase 1: Foundation
├── Storage layer (SQLite schema + basic CRUD)
├── Drive client wrapper (auth + files.list)
└── CLI skeleton (command routing)

Phase 2: Crawl
├── Crawler core logic
├── Permission extraction
└── Crawl command integration

Phase 3: Process
├── File download capability
├── Extractor registry + PDF/DOCX/TXT extractors
├── LLM summarizer integration
├── Embedding generation
├── ChromaDB integration
└── Process command integration

Phase 4: Search
├── OAuth flow for users
├── Permission filter logic
├── Vector search with filtering
├── Result formatting (JSON)
└── Search command integration

Phase 5: Polish
├── Incremental sync (changes API)
├── Progress reporting
├── Error handling + retry
└── Configuration management
```

### Key Dependencies

- **Crawl requires:** Storage (SQLite), Drive client
- **Process requires:** Storage, Drive client, Extractors, LLM, Embedder, Vector store
- **Search requires:** Vector store (populated), Permission filter, OAuth
- **Incremental sync requires:** Crawl (working), Storage (change token)

## Sources

### Official Documentation (HIGH confidence)
- [Google Drive API - Retrieve Changes](https://developers.google.com/workspace/drive/api/guides/manage-changes)
- [Google Drive API - Changes Overview](https://developers.google.com/workspace/drive/api/guides/change-overview)
- [ChromaDB Documentation](https://docs.trychroma.com/docs/overview/introduction)
- [Google Domain-Wide Delegation](https://support.google.com/a/answer/162106?hl=en)

### Architecture Patterns (MEDIUM confidence)
- [Milvus - Semantic Search Architecture](https://milvus.io/ai-quick-reference/whats-the-typical-architecture-for-a-semantic-search-system)
- [LlamaIndex - Document Summary Index](https://www.llamaindex.ai/blog/a-new-document-summary-index-for-llm-powered-qa-systems-9a32ece2f9ec)
- [SQLite RAG Architecture](https://blog.sqlite.ai/building-a-rag-on-sqlite)
- [OAuth CLI Best Practices](https://workos.com/blog/best-practices-for-cli-authentication-a-technical-guide)

### Permission Filtering (MEDIUM confidence)
- [Azure AI Search - Document Level Access Control](https://learn.microsoft.com/en-us/azure/search/search-document-level-access-overview)
- [AWS Bedrock - Metadata Filtering for Access Control](https://aws.amazon.com/blogs/machine-learning/access-control-for-vector-stores-using-metadata-filtering-with-knowledge-bases-for-amazon-bedrock/)
- [Google Drive - Inherited Permissions](https://florbs.io/blogs/inherited-permissions-in-google-drive-explained)

### Document Processing (MEDIUM confidence)
- [Docling - Document Processing](https://github.com/docling-project/docling)
- [NVIDIA - PDF Data Extraction](https://developer.nvidia.com/blog/approaches-to-pdf-data-extraction-for-information-retrieval/)

---
*Architecture research for: Permission-aware semantic search over Google Drive*
*Researched: 2026-02-01*
