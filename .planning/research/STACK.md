# Stack Research: Sift

**Domain:** Permission-aware semantic search CLI over Google Drive
**Researched:** 2026-02-01
**Confidence:** HIGH

## Recommended Stack

### Core Technologies

| Technology | Version | Purpose | Why Recommended | Confidence |
|------------|---------|---------|-----------------|------------|
| Python | >=3.10 | Runtime | Required by sentence-transformers; 3.10+ is Google's recommended minimum (3.8/3.9 EOL). Most libraries support through 3.14. | HIGH |
| google-api-python-client | 2.188.0 | Google Drive API | Official Google library, actively maintained, full Drive API v3 support. Includes cached discovery docs for reliability. | HIGH |
| google-auth | 2.48.0 | Authentication base | Official Google auth library, supports both service accounts and OAuth 2.0. Released Jan 26, 2026. | HIGH |
| google-auth-oauthlib | 1.2.4 | OAuth flow | Provides InstalledAppFlow for CLI OAuth. Standard pattern for desktop/CLI apps. No built-in credential storage but standard JSON file approach works. | HIGH |
| SQLAlchemy | 2.0.46 | ORM for SQLite | Industry standard Python ORM. 2.0 API is type-hint friendly. Better for schema evolution than Peewee. Alembic available for migrations. | HIGH |
| ChromaDB | 1.4.1 | Vector database | Embedded vector DB with zero setup. 2025 Rust rewrite delivers 4x performance. Perfect for local-only semantic search up to 10M vectors. | HIGH |
| Typer | 0.21.1 | CLI framework | Built on Click with modern type hints. Automatic help generation, shell completion. Pairs well with Rich for output. | HIGH |

### Embedding & LLM

| Technology | Version | Purpose | Why Recommended | Confidence |
|------------|---------|---------|-----------------|------------|
| sentence-transformers | 5.2.2 | Embedding models | State-of-the-art embeddings, 10k+ models on HuggingFace. ChromaDB default integration. Requires Python >=3.10. | HIGH |
| nomic-embed-text-v1.5 | latest | Embedding model | 8192 token context (vs 512 for older models), 768 dimensions, open source, 86% top-5 accuracy. Better than all-MiniLM-L6-v2. | MEDIUM |
| anthropic | 0.77.0 | LLM for summarization | Official Anthropic SDK, Claude for high-quality document summarization. Type-safe, streaming support. | HIGH |
| litellm | 1.81.6 | LLM abstraction (optional) | Unified interface for 100+ LLMs. Useful if switching between providers or using multiple models. MIT licensed. | MEDIUM |

### Supporting Libraries

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| Rich | 14.3.2 | CLI output formatting | Always - beautiful tables, progress bars, JSON output. Typer optional dependency. |
| Pydantic | 2.12.5 | Data validation | Always - type-safe models for Drive metadata, permissions, search results. |
| httpx | latest | HTTP client | Included via anthropic SDK. Use for any additional HTTP needs. |
| python-dotenv | latest | Environment config | API keys, OAuth client secrets. Keep secrets out of code. |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| pytest | Testing | Standard Python testing. Use pytest-asyncio for async tests. |
| ruff | Linting + formatting | Fast, replaces black + isort + flake8. Configure in pyproject.toml. |
| mypy | Type checking | Enforce type safety with strict mode. All dependencies have type stubs. |
| pre-commit | Git hooks | Run ruff and mypy before commits. |

## Installation

```bash
# Create virtual environment (Python 3.10+)
python3.10 -m venv .venv
source .venv/bin/activate

# Core dependencies
pip install \
    google-api-python-client==2.188.0 \
    google-auth==2.48.0 \
    google-auth-oauthlib==1.2.4 \
    sqlalchemy==2.0.46 \
    chromadb==1.4.1 \
    typer[all]==0.21.1 \
    sentence-transformers==5.2.2 \
    anthropic==0.77.0 \
    pydantic==2.12.5 \
    python-dotenv

# Dev dependencies
pip install \
    pytest \
    pytest-asyncio \
    ruff \
    mypy \
    pre-commit
```

## Alternatives Considered

| Category | Recommended | Alternative | When to Use Alternative |
|----------|-------------|-------------|-------------------------|
| ORM | SQLAlchemy 2.0 | Peewee | If project stays tiny (<5 tables) and no migrations needed. Peewee is 6.6k LOC single file. |
| ORM | SQLAlchemy 2.0 | SQLModel | If building FastAPI web service. SQLModel combines SQLAlchemy + Pydantic but adds complexity for CLI. |
| Vector DB | ChromaDB | FAISS | If pure speed matters more than features. FAISS has no persistence - you manage storage. |
| Vector DB | ChromaDB | Qdrant | If scaling beyond 10M vectors or need real-time updates in production. Overkill for local CLI. |
| CLI | Typer | Click | If you need maximum control or have existing Click codebase. Typer is built on Click anyway. |
| CLI | Typer | argparse | Never - requires too much boilerplate for modern CLI expectations. |
| Embeddings | nomic-embed-text | all-MiniLM-L6-v2 | Never - MiniLM is outdated (2019), 512 token limit, 28% top-1 accuracy vs modern models. |
| Embeddings | nomic-embed-text | OpenAI text-embedding-3-small | If you want API-based embeddings (no GPU needed) and can pay per request. Better accuracy but adds cost/latency. |
| Embeddings | nomic-embed-text | bge-base-en-v1.5 | If handling Chinese content or need maximum retrieval accuracy for context-heavy queries. Similar performance otherwise. |
| LLM | anthropic SDK | litellm | If you need provider flexibility (swap Claude for GPT-4 for Gemini). Adds abstraction layer. |
| LLM | anthropic SDK | openai SDK | If using OpenAI models instead of Claude. Similar API patterns. |

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| PyDrive / PyDrive2 | Wrapper for Drive API v2 (deprecated). V3 is current. Adds unnecessary abstraction. | google-api-python-client directly |
| oauth2client | Officially deprecated by Google. | google-auth + google-auth-oauthlib |
| all-MiniLM-L6-v2 | 2019 architecture, 512 token limit, poor accuracy (28% top-1) on modern benchmarks. | nomic-embed-text-v1.5 or bge-base-en-v1.5 |
| Peewee for this project | Lacks migration support (Alembic). Will need schema changes as features grow. | SQLAlchemy 2.0 |
| FAISS alone | Library not database - no built-in persistence, metadata, or filtering. | ChromaDB (wraps similar algorithms with persistence) |
| Pinecone/Weaviate/Milvus | Cloud-hosted or complex setup. Overkill for local-only CLI tool. | ChromaDB |
| argparse | Verbose, no type hints, no auto-complete, poor help formatting. | Typer |

## Stack Patterns by Variant

**If indexing is service-account only (no user OAuth):**
- Use `google.oauth2.service_account.Credentials.from_service_account_file()`
- Share target folders with service account email
- Simpler - no token refresh handling needed

**If CLI needs user OAuth (accessing user's own Drive):**
- Use `InstalledAppFlow.from_client_secrets_file()` with `run_local_server()`
- Store tokens in `~/.config/sift/token.json`
- Handle token refresh via `credentials.refresh(Request())`

**If summarization needs to be fast/cheap:**
- Use Claude 3.5 Sonnet ($3/1M input) instead of Opus ($15/1M)
- Consider batching documents for summarization
- Cache summaries in SQLite - don't re-summarize unchanged files

**If embedding needs to be offline/airgapped:**
- Use sentence-transformers with local model (nomic-embed-text downloads once)
- ChromaDB runs fully local
- Only LLM summarization needs network (can be optional feature)

## Version Compatibility

| Package A | Compatible With | Notes |
|-----------|-----------------|-------|
| sentence-transformers 5.2.2 | Python >=3.10 | Strict requirement - older Python won't work |
| chromadb 1.4.1 | sentence-transformers | ChromaDB uses ST by default for embeddings |
| typer 0.21.1 | click (any) | Typer depends on Click, installs automatically |
| typer 0.21.1 | rich (optional) | Install typer[all] to include Rich |
| sqlalchemy 2.0.46 | pydantic 2.x | Both use modern Python type hints |
| anthropic 0.77.0 | pydantic 2.x | SDK uses Pydantic for response models |

## Architecture Implications

Based on stack choices:

1. **SQLite + ChromaDB separation**: Keep relational data (file metadata, permissions, sync state) in SQLite. Keep embeddings in ChromaDB. Don't try to put everything in one store.

2. **Embedding at index time**: Generate embeddings when indexing, not at query time. ChromaDB stores them persistently.

3. **Summary caching**: Store LLM summaries in SQLite with file hash. Only re-summarize when content changes.

4. **Permission filtering at query time**: Store permissions in SQLite, filter ChromaDB results against user's access rights.

5. **CLI output as JSON**: Use `--json` flag pattern for agent consumption. Rich formatting for human mode.

## Sources

### Official Documentation (HIGH confidence)
- [Google Drive API Python Quickstart](https://developers.google.com/drive/api/quickstart/python)
- [google-api-python-client OAuth docs](https://googleapis.github.io/google-api-python-client/docs/oauth.html)
- [ChromaDB PyPI](https://pypi.org/project/chromadb/) - v1.4.1, Jan 14, 2026
- [Typer PyPI](https://pypi.org/project/typer/) - v0.21.1, Jan 6, 2026
- [SQLAlchemy PyPI](https://pypi.org/project/sqlalchemy/) - v2.0.46, Jan 21, 2026
- [sentence-transformers PyPI](https://pypi.org/project/sentence-transformers/) - v5.2.2, Jan 27, 2026
- [anthropic PyPI](https://pypi.org/project/anthropic/) - v0.77.0, Jan 29, 2026
- [google-auth PyPI](https://pypi.org/project/google-auth/) - v2.48.0, Jan 26, 2026
- [Rich PyPI](https://pypi.org/project/rich/) - v14.3.2, Feb 1, 2026
- [Pydantic PyPI](https://pypi.org/project/pydantic/) - v2.12.5, Nov 26, 2025
- [LiteLLM PyPI](https://pypi.org/project/litellm/) - v1.81.6, Feb 1, 2026

### Ecosystem Research (MEDIUM confidence)
- [Sentence Transformers Semantic Search](https://sbert.net/examples/applications/semantic-search/README.html)
- [ChromaDB GitHub](https://github.com/chroma-core/chroma) - 2025 Rust rewrite details
- [Typer Alternatives Comparison](https://typer.tiangolo.com/alternatives/)
- [Best Embedding Models 2026](https://www.bentoml.com/blog/a-guide-to-open-source-embedding-models)
- [Vector Database Comparison](https://liquidmetal.ai/casesAndBlogs/vector-comparison/)
- [Python Packaging src layout](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/)

### Community Patterns (verified)
- [Simon Willison - Google OAuth for CLI](https://til.simonwillison.net/googlecloud/google-oauth-cli-application)
- [Google OAuth Server-to-Server](https://developers.google.com/identity/protocols/oauth2/service-account)

---
*Stack research for: sift - semantic search CLI for Google Drive*
*Researched: 2026-02-01*
