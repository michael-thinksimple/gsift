# gsift

## What This Is

A semantic search layer for Google Drive, built for AI agents. Indexes Drive paths with a service account, generates summaries and embeddings, and provides a CLI that returns permission-filtered results as JSON for LLM consumption.

## Current State

**Version:** v1.0 MVP (shipped 2026-02-05)
**Codebase:** 7,656 LOC Python across 31 modules
**Tech Stack:** Python 3.11+, SQLite, ChromaDB, LiteLLM, sentence-transformers, Whisper

### What's Working

- `gsift index` — Crawl Drive paths, capture metadata + permissions, incremental sync
- `gsift process` — Extract content, generate summaries, create embeddings
- `gsift search` — Semantic search with permission filtering, JSON output
- `gsift status` / `gsift doctor` — Index statistics and health checks
- `gsift auth` — OAuth login/logout/status

### Supported Formats

- Google Workspace: Docs, Sheets, Slides
- Documents: PDF, DOCX
- Media: Images (vision descriptions), Videos (Whisper transcription)

## Core Value

AI agents can find relevant files in Google Drive with semantic search, respecting the authenticated user's permissions.

## Requirements

### Validated (v1.0)

- ✓ Index Drive paths with service account — v1.0
- ✓ Capture file metadata and permissions in SQLite — v1.0
- ✓ Extract content from Docs/Sheets/Slides/PDF/DOCX — v1.0
- ✓ Generate LLM summaries for embedding composition — v1.0
- ✓ Create embeddings in ChromaDB — v1.0
- ✓ OAuth authentication with permission filtering — v1.0
- ✓ JSON output for agent consumption — v1.0
- ✓ Incremental sync via Changes API — v1.0
- ✓ Media processing (images, videos) — v1.0

### Active

(None — run `/gsd:new-milestone` to define v1.1 requirements)

### Out of Scope

- Fetching actual file content — handled by `gog drive download`
- Real-time sync / watching for changes — incremental sync via Changes API is sufficient
- Web UI — CLI only, JSON output is the interface
- Multi-tenant hosted service — local tool for now
- PDF OCR for scanned documents — recommend Google's built-in OCR

## Context

- Building an agent system that needs Drive access to find relevant data
- `gog` CLI available for Google OAuth and file operations
- Service account has access to organizational/shared drives
- Files fetched by `gog drive download` using URLs returned by search

## Constraints

- **Tech stack**: Python 3.11+
- **Storage**: Local SQLite + ChromaDB (profile-based isolation)
- **Auth**: Service account for indexing, OAuth for search
- **Output**: JSON format for LLM/agent consumption
- **Architecture**: Library + thin CLI wrapper (API server ready)

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| SQLite + ChromaDB for storage | Simple local setup, no infrastructure | ✓ Good |
| Summaries instead of full content embeddings | Captures essence without chunking complexity | ✓ Good |
| OAuth for search identity | User permissions filtered naturally | ✓ Good |
| JSON output for CLI | Designed for LLM/agent consumption | ✓ Good |
| Hostable architecture | Core as library, CLI as wrapper | ✓ Good |
| Package name: gsift | Available on PyPI, consistent naming | ✓ Good |
| XDG directory layout | Cross-platform, clean separation | ✓ Good |
| Profile-based multi-index | Multiple indexes via --profile flag | ✓ Good |
| LiteLLM for LLM abstraction | Provider-agnostic, easy switching | ✓ Good |
| Changes API for incremental sync | Efficient delta updates | ✓ Good |
| Vision model for images | Rich descriptions for search | ✓ Good |
| Whisper for video transcription | Local processing, no API costs | ✓ Good |

---
*Last updated: 2026-02-05 after v1.0 milestone completion*
