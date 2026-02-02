# gsift

## What This Is

A semantic search layer for Google Drive, built for AI agents. Indexes Drive paths with a service account, generates summaries and embeddings, and provides a CLI that returns permission-filtered results as JSON for LLM consumption.

## Core Value

AI agents can find relevant files in Google Drive with semantic search, respecting the authenticated user's permissions.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] Index specified Drive paths using service account (metadata + permissions)
- [ ] Store file metadata and permissions in SQLite
- [ ] Download files and generate LLM summaries
- [ ] Embed summaries in ChromaDB for semantic search
- [ ] CLI authenticates user via OAuth
- [ ] Hybrid search (semantic on summaries + keyword on metadata)
- [ ] Filter search results by authenticated user's permissions
- [ ] Return results as JSON with full metadata + summaries
- [ ] Return file IDs and URLs for downstream fetching

### Out of Scope

- Fetching actual file content — handled by `gog drive download`
- Real-time sync / watching for changes — batch indexing only for v1
- Web UI — CLI only for v1
- Multi-tenant hosted service — local tool for now

## Context

- Building an agent system that needs Drive access to find relevant data
- `gog` CLI already available for Google OAuth and file operations
- Service account has access to organizational/shared drives
- Files will be fetched by `gog drive download` using URLs returned by search

## Constraints

- **Tech stack**: Python preferred (familiar), open to alternatives if justified
- **Storage**: Local only for v1 — SQLite for metadata, ChromaDB for vectors
- **Auth**: Service account for indexing, OAuth for search (user identity)
- **Output**: JSON format for LLM consumption
- **Architecture**: Hostable design — core logic as library, CLI as thin wrapper. Enables future API server without refactoring.

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| SQLite + ChromaDB for storage | Simple local setup, no infrastructure, can migrate later | — Pending |
| Summaries instead of full content embeddings | More manageable, captures essence without chunking complexity | — Pending |
| OAuth for search identity | User authenticates as themselves, permissions filtered naturally | — Pending |
| JSON output for CLI | Designed for LLM/agent consumption, not human-first | — Pending |
| Hostable architecture | Design core as library from start; enables future API server without refactoring | — Pending |
| Package name: gsift | 'sift' taken on PyPI; 'gsift' available and consistent across package/CLI/import | ✓ Good |
| XDG directory layout | Config in ~/.config/gsift/, data in ~/.local/share/gsift/; clean, standard | ✓ Good |
| Profile-based multi-index | Support multiple indexes via --profile flag; require_profile config for strict mode | ✓ Good |

---
*Last updated: 2026-02-01 after Phase 1 context gathering*
