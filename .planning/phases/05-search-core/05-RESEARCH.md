# Phase 5: Search Core - Research

**Researched:** 2026-02-02
**Domain:** OAuth authentication, semantic search, permission filtering
**Confidence:** HIGH

## Summary

This phase adds OAuth-based user authentication and semantic search with permission filtering. The core technologies are well-established: Google's `google-auth-oauthlib` library for OAuth flows, ChromaDB for vector search with metadata filtering, and sentence-transformers for query embedding. The codebase already has ChromaDB and sentence-transformers integrated from Phase 4.

The main integration challenge is connecting user identity (from OAuth) to the indexed permissions (stored in SQLite). The approach per CONTEXT.md decisions is to match against indexed permissions without live API verification, accepting potential staleness. Permission matching will compare the OAuth user's email against permission records of type "user", plus domain permissions and "anyone" shares.

**Primary recommendation:** Use `InstalledAppFlow.run_local_server()` for OAuth with token storage per profile, embed query text with same model as documents, filter ChromaDB results against indexed permissions by email/domain matching.

## Standard Stack

The established libraries/tools for this domain:

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| google-auth-oauthlib | >=1.0.0 | OAuth flow for CLI | Google's official library for installed app OAuth |
| google-auth | >=2.0.0 | Credential management | Core auth library, already in project |
| chromadb | >=1.4.0 | Vector search | Already integrated in Phase 4 |
| sentence-transformers | >=5.2.0 | Query embedding | Already integrated in Phase 4 |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| google-api-python-client | >=2.180.0 | OAuth2 userinfo API | Extract user email from OAuth token |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| run_local_server() | run_console() | Console requires manual copy-paste, worse UX |
| Profile-based token storage | Single global token | Conflicts with existing --profile pattern |

**Installation:**
```bash
# Already have google-auth via project deps
pip install google-auth-oauthlib
# Or update pyproject.toml:
# "google-auth-oauthlib>=1.0.0"
```

## Architecture Patterns

### Recommended Project Structure
```
src/gsift/
├── auth/                    # NEW: OAuth module
│   ├── __init__.py
│   ├── oauth.py             # OAuth flow, token management
│   └── identity.py          # User identity extraction
├── search/                  # NEW: Search module
│   ├── __init__.py
│   ├── query_parser.py      # Parse inline filters from query
│   ├── searcher.py          # Semantic search orchestration
│   └── permission_filter.py # Filter results by user permissions
├── core/
│   └── config.py            # Add OAuthConfig model
└── cli/
    └── main.py              # Add `auth` and `search` commands
```

### Pattern 1: OAuth Token Storage Per Profile
**What:** Store OAuth tokens in profile-specific files following the existing data directory pattern
**When to use:** All OAuth operations
**Example:**
```python
# Source: Google auth docs + existing gsift patterns
from pathlib import Path
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

def get_token_path(profile: str) -> Path:
    """Get token file path for profile."""
    from gsift.core.config import get_data_dir
    return get_data_dir(profile) / "oauth_token.json"

def load_credentials(profile: str, scopes: list[str]) -> Credentials | None:
    """Load saved OAuth credentials for profile."""
    token_path = get_token_path(profile)
    if not token_path.exists():
        return None

    creds = Credentials.from_authorized_user_file(str(token_path), scopes)
    return creds if creds.valid or creds.refresh_token else None

def save_credentials(profile: str, creds: Credentials) -> None:
    """Save OAuth credentials to profile-specific file."""
    token_path = get_token_path(profile)
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(creds.to_json())
```

### Pattern 2: User Identity Extraction
**What:** Get user email from OAuth credentials using the userinfo API
**When to use:** After OAuth flow completes, for permission filtering
**Example:**
```python
# Source: Google Identity docs
from googleapiclient.discovery import build

def get_user_identity(credentials: Credentials) -> dict:
    """Extract user info from OAuth credentials.

    Returns:
        Dict with 'email', 'name', 'domain' (if workspace user)
    """
    service = build('oauth2', 'v2', credentials=credentials)
    user_info = service.userinfo().get().execute()

    email = user_info.get('email', '')
    domain = email.split('@')[1] if '@' in email else None

    return {
        'email': email,
        'name': user_info.get('name'),
        'domain': domain,  # For domain permission matching
    }
```

### Pattern 3: Inline Filter Parsing
**What:** Extract field:value pairs from natural language query
**When to use:** Processing search queries with inline filters
**Example:**
```python
import re
from dataclasses import dataclass

@dataclass
class ParsedQuery:
    """Parsed search query with extracted filters."""
    text: str              # Remaining text for semantic search
    filters: dict[str, str]  # Extracted field:value pairs

def parse_query(query: str) -> ParsedQuery:
    """Parse query string extracting inline filters.

    Supports: type:doc folder:Finance owner:alice@example.com
    Values with spaces must be quoted: folder:"Q4 Reports"
    """
    # Pattern: field:value or field:"value with spaces"
    pattern = r'(\w+):(?:"([^"]+)"|(\S+))'

    filters = {}
    for match in re.finditer(pattern, query):
        field = match.group(1)
        value = match.group(2) or match.group(3)
        filters[field] = value

    # Remove filter expressions from query text
    text = re.sub(pattern, '', query).strip()
    # Collapse multiple spaces
    text = re.sub(r'\s+', ' ', text)

    return ParsedQuery(text=text, filters=filters)
```

### Pattern 4: Permission Filtering
**What:** Filter search results to files the user can access
**When to use:** After semantic search, before returning results
**Example:**
```python
# Source: CONTEXT.md decisions
def can_access_file(user_email: str, user_domain: str | None,
                    permissions: list[dict]) -> bool:
    """Check if user can access file based on indexed permissions.

    Matches against:
    - User's email address (type="user")
    - User's domain (type="domain")
    - Anyone shares (type="anyone")

    Does NOT expand groups (deferred per CONTEXT.md).
    """
    for perm in permissions:
        perm_type = perm.get('type')

        # Anyone with link
        if perm_type == 'anyone':
            return True

        # Domain permission
        if perm_type == 'domain' and user_domain:
            if perm.get('domain') == user_domain:
                return True

        # User-specific permission
        if perm_type == 'user':
            if perm.get('email_address', '').lower() == user_email.lower():
                return True

    return False
```

### Pattern 5: ChromaDB Cosine Distance to Score
**What:** Convert ChromaDB distance to 0-1 similarity score
**When to use:** Presenting search results
**Example:**
```python
# Source: ChromaDB FAQ
# ChromaDB with cosine space returns distance (0 = identical)
# Similarity = 1 - distance

def distance_to_score(distance: float) -> float:
    """Convert ChromaDB cosine distance to similarity score.

    Args:
        distance: ChromaDB distance (0 = identical, 2 = opposite)

    Returns:
        Score in range 0.0-1.0 (1.0 = most similar)
    """
    # Clamp to valid range for edge cases
    return max(0.0, min(1.0, 1.0 - distance))
```

### Anti-Patterns to Avoid
- **Live permission verification on every search:** Makes search slow, defeats caching. Use indexed permissions per CONTEXT.md.
- **Embedding query differently than documents:** Query must use same compose_text pattern (though without summary - just embed the query text directly).
- **Storing OAuth tokens in config.yaml:** Tokens are credentials; keep separate from config in data directory.
- **Blocking on OAuth in non-interactive contexts:** Check for existing token first, only prompt if needed.

## Don't Hand-Roll

Problems that look simple but have existing solutions:

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| OAuth flow | Custom HTTP server | InstalledAppFlow.run_local_server() | Handles PKCE, redirect, token exchange |
| Token refresh | Manual refresh logic | Credentials.refresh() + before_request() | google-auth handles automatically |
| User identity | Parse JWT manually | oauth2 userinfo API | Official API, handles edge cases |
| Filter parsing | Split on spaces | Regex with quoted string support | "folder:Q4 Reports" needs quote handling |
| Credential storage | Pickle/custom format | Credentials.to_json() / from_authorized_user_file() | Standard format, version-compatible |

**Key insight:** Google auth libraries handle the OAuth complexity (PKCE, token refresh, expiry). The search filtering can be simple because permissions are pre-indexed - just match email/domain strings.

## Common Pitfalls

### Pitfall 1: Wrong OAuth Scopes
**What goes wrong:** Using drive.readonly when you only need userinfo; using metadata.readonly and losing permission visibility
**Why it happens:** Confusion about scope capabilities
**How to avoid:** Use `openid email` for identity + `drive.readonly` for permission verification IF needed. Per CONTEXT.md, we use indexed permissions, so we primarily need identity scopes.
**Warning signs:** "Insufficient permissions" errors, missing email in userinfo response

**Recommended scopes:**
```python
OAUTH_SCOPES = [
    'openid',
    'https://www.googleapis.com/auth/userinfo.email',
    'https://www.googleapis.com/auth/userinfo.profile',
]
# Note: drive.readonly NOT needed for search - we use indexed permissions
```

### Pitfall 2: Token Expiry Handling
**What goes wrong:** Token expires mid-session, search fails
**Why it happens:** Access tokens expire after 1 hour; forgetting to handle refresh
**How to avoid:** Check `credentials.valid` before use; call `credentials.refresh(Request())` if expired but has refresh_token
**Warning signs:** Search works initially then fails, 401 errors

```python
from google.auth.transport.requests import Request

def ensure_valid_credentials(creds: Credentials) -> Credentials:
    """Ensure credentials are valid, refreshing if needed."""
    if creds.valid:
        return creds

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        return creds

    raise AuthenticationError("Credentials expired and cannot be refreshed")
```

### Pitfall 3: ChromaDB Distance vs Similarity Confusion
**What goes wrong:** Lower scores ranked higher, inverted relevance display
**Why it happens:** ChromaDB returns distance (lower = more similar), users expect score (higher = better)
**How to avoid:** Convert distance to score: `score = 1 - distance`
**Warning signs:** Most relevant results at bottom, score 0.1 for perfect match

### Pitfall 4: Case-Sensitive Email Matching
**What goes wrong:** User alice@example.com doesn't match permission for Alice@Example.com
**Why it happens:** Direct string comparison
**How to avoid:** Always lowercase both sides when comparing emails
**Warning signs:** User can't find files they definitely have access to

### Pitfall 5: Empty Query Text After Filter Extraction
**What goes wrong:** Query is "type:doc folder:Finance" with no semantic text
**Why it happens:** User wants metadata-only filter, no semantic search
**How to avoid:** Handle gracefully - if text is empty, skip embedding, return all ChromaDB results matching metadata filters
**Warning signs:** Empty embedding error, zero results for valid filter queries

### Pitfall 6: OAuth Client Secrets Location
**What goes wrong:** Client secrets hardcoded or in wrong location
**Why it happens:** Different location than service account
**How to avoid:** Store client_secret.json in config directory per profile, similar to service account pattern
**Warning signs:** FileNotFoundError on auth login, credentials work on one machine but not another

## Code Examples

Verified patterns from official sources:

### Complete OAuth Flow
```python
# Source: Google OAuth docs + project patterns
from pathlib import Path
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

OAUTH_SCOPES = [
    'openid',
    'https://www.googleapis.com/auth/userinfo.email',
]

class OAuthManager:
    """Manage OAuth credentials per profile."""

    def __init__(self, profile: str, client_secrets_path: Path):
        self.profile = profile
        self.client_secrets_path = client_secrets_path
        self._credentials: Credentials | None = None

    @property
    def token_path(self) -> Path:
        from gsift.core.config import get_data_dir
        return get_data_dir(self.profile) / "oauth_token.json"

    def get_credentials(self) -> Credentials | None:
        """Load existing credentials, refreshing if needed."""
        if self._credentials and self._credentials.valid:
            return self._credentials

        if self.token_path.exists():
            self._credentials = Credentials.from_authorized_user_file(
                str(self.token_path), OAUTH_SCOPES
            )

            if self._credentials.expired and self._credentials.refresh_token:
                self._credentials.refresh(Request())
                self._save_credentials()

            if self._credentials.valid:
                return self._credentials

        return None

    def login(self) -> Credentials:
        """Initiate OAuth login flow."""
        flow = InstalledAppFlow.from_client_secrets_file(
            str(self.client_secrets_path),
            scopes=OAUTH_SCOPES,
        )

        self._credentials = flow.run_local_server(
            host='localhost',
            port=8080,
            authorization_prompt_message='Opening browser for authentication...',
            success_message='Authentication successful. You may close this window.',
            open_browser=True,
        )

        self._save_credentials()
        return self._credentials

    def logout(self) -> None:
        """Remove stored credentials."""
        if self.token_path.exists():
            self.token_path.unlink()
        self._credentials = None

    def _save_credentials(self) -> None:
        """Persist credentials to disk."""
        if self._credentials:
            self.token_path.parent.mkdir(parents=True, exist_ok=True)
            self.token_path.write_text(self._credentials.to_json())

    def get_user_email(self) -> str | None:
        """Get authenticated user's email."""
        creds = self.get_credentials()
        if not creds:
            return None

        service = build('oauth2', 'v2', credentials=creds)
        user_info = service.userinfo().get().execute()
        return user_info.get('email')
```

### Semantic Search with Permission Filtering
```python
# Source: ChromaDB docs + project patterns
from dataclasses import dataclass
from typing import Optional

@dataclass
class SearchResult:
    """Single search result with metadata."""
    file_id: str
    name: str
    path: str
    mime_type: str
    web_view_link: str
    summary: str
    score: float  # 0.0-1.0, higher is more relevant

class Searcher:
    """Semantic search with permission filtering."""

    def __init__(
        self,
        embedder: EmbeddingService,
        vector_store: ChromaVectorStore,
        metadata_store: SQLiteMetadataStore,
    ):
        self.embedder = embedder
        self.vector_store = vector_store
        self.metadata_store = metadata_store

    def search(
        self,
        query: str,
        user_email: str,
        limit: int = 10,
        filters: Optional[dict] = None,
    ) -> list[SearchResult]:
        """Execute semantic search with permission filtering.

        Args:
            query: Natural language search query
            user_email: Authenticated user's email for permission filtering
            limit: Maximum results to return
            filters: Optional metadata filters (type, folder, etc.)

        Returns:
            List of SearchResult objects, sorted by relevance
        """
        # Parse inline filters from query
        parsed = parse_query(query)
        combined_filters = {**(filters or {}), **parsed.filters}

        # Handle empty semantic query (filter-only search)
        if not parsed.text.strip():
            return self._filter_only_search(user_email, limit, combined_filters)

        # Generate query embedding
        query_embedding = self.embedder.model.encode(
            parsed.text,
            convert_to_numpy=True,
        ).tolist()

        # Build ChromaDB where clause for metadata filters
        where = self._build_where_clause(combined_filters)

        # Query ChromaDB (get more than limit to account for permission filtering)
        vector_results = self.vector_store.query(
            embedding=query_embedding,
            n_results=limit * 3,  # Fetch extra for permission filtering
            where=where,
        )

        # Filter by permissions and enrich with metadata
        results = []
        user_domain = user_email.split('@')[1] if '@' in user_email else None

        for vr in vector_results:
            file_data = self.metadata_store.get_file_with_permissions(vr['file_id'])
            if not file_data:
                continue

            # Permission check
            if not can_access_file(user_email, user_domain, file_data['permissions']):
                continue

            results.append(SearchResult(
                file_id=vr['file_id'],
                name=file_data['name'],
                path=file_data['path'],
                mime_type=file_data['mime_type'],
                web_view_link=file_data['web_view_link'],
                summary=file_data.get('summary', ''),
                score=distance_to_score(vr['distance']),
            ))

            if len(results) >= limit:
                break

        return results

    def _build_where_clause(self, filters: dict) -> dict | None:
        """Build ChromaDB where clause from filters."""
        if not filters:
            return None

        # Map filter names to ChromaDB metadata fields
        field_map = {
            'type': 'mime_type',
            'folder': 'path',
            # Add more mappings as needed
        }

        conditions = []
        for key, value in filters.items():
            chroma_field = field_map.get(key, key)

            # Handle 'type' shortcuts (doc -> application/vnd.google-apps.document)
            if key == 'type':
                value = self._expand_type_shortcut(value)

            # Folder filter: use $contains for path matching
            if key == 'folder':
                conditions.append({chroma_field: {'$contains': value}})
            else:
                conditions.append({chroma_field: value})

        if len(conditions) == 1:
            return conditions[0]
        return {'$and': conditions}

    def _expand_type_shortcut(self, shortcut: str) -> str:
        """Expand type shortcuts to MIME types."""
        shortcuts = {
            'doc': 'application/vnd.google-apps.document',
            'sheet': 'application/vnd.google-apps.spreadsheet',
            'slide': 'application/vnd.google-apps.presentation',
            'pdf': 'application/pdf',
        }
        return shortcuts.get(shortcut.lower(), shortcut)
```

### CLI Auth Commands
```python
# Source: Typer patterns + existing gsift CLI
import typer

auth_app = typer.Typer(help="Authentication commands")

@auth_app.callback(invoke_without_command=True)
def auth_status(ctx: typer.Context) -> None:
    """Show current authentication status."""
    cli_ctx = get_ctx(ctx)
    profile = cli_ctx.get("profile", "default")
    json_output = cli_ctx.get("json_output", False)

    oauth = get_oauth_manager(profile)
    creds = oauth.get_credentials()

    if creds and creds.valid:
        email = oauth.get_user_email()
        if json_output:
            typer.echo(json.dumps({"authenticated": True, "email": email}))
        else:
            typer.echo(f"Authenticated as: {email}")
    else:
        if json_output:
            typer.echo(json.dumps({"authenticated": False}))
        else:
            typer.echo("Not authenticated. Run 'gsift auth login' to authenticate.")

@auth_app.command()
def login(ctx: typer.Context) -> None:
    """Authenticate via OAuth."""
    cli_ctx = get_ctx(ctx)
    profile = cli_ctx.get("profile", "default")
    json_output = cli_ctx.get("json_output", False)

    oauth = get_oauth_manager(profile)

    try:
        oauth.login()
        email = oauth.get_user_email()

        if json_output:
            typer.echo(json.dumps({"status": "success", "email": email}))
        else:
            typer.echo(f"Successfully authenticated as: {email}")
    except Exception as e:
        error = GsiftError(code="AUTH_ERROR", message=str(e))
        typer.echo(format_error(error, json_output), err=True)
        raise typer.Exit(code=1)

@auth_app.command()
def logout(ctx: typer.Context) -> None:
    """Remove stored authentication."""
    cli_ctx = get_ctx(ctx)
    profile = cli_ctx.get("profile", "default")
    json_output = cli_ctx.get("json_output", False)

    oauth = get_oauth_manager(profile)
    oauth.logout()

    if json_output:
        typer.echo(json.dumps({"status": "success"}))
    else:
        typer.echo("Logged out successfully.")
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| OAuth 1.0 / API keys | OAuth 2.0 with PKCE | 2019+ | InstalledAppFlow handles PKCE automatically |
| Manual token refresh | google-auth auto-refresh | Always | Use Credentials.refresh() or rely on before_request() |
| Global singleton auth | Profile-based tokens | Project pattern | Matches existing --profile architecture |

**Deprecated/outdated:**
- `run_console()`: Still works but worse UX than `run_local_server()` for desktop apps
- OAuth 2.0 without PKCE: InstalledAppFlow uses PKCE by default now
- `oauth2client` library: Deprecated, replaced by `google-auth` and `google-auth-oauthlib`

## Open Questions

Things that couldn't be fully resolved:

1. **Minimum relevance threshold**
   - What we know: ChromaDB returns all results sorted by distance; some results may have low relevance
   - What's unclear: Should there be a default threshold (e.g., score < 0.3 filtered out)?
   - Recommendation: Per Claude's discretion - suggest no threshold by default, let user see all results up to limit. Can add `--min-score` flag if needed.

2. **Default field set for results**
   - What we know: CONTEXT.md says "reasonable core set (id, name, mimeType, webViewLink, summary, score)"
   - What's unclear: Exact default composition
   - Recommendation: Default to `id, name, path, mimeType, webViewLink, score`. Summary optionally shown with `--include-summary` or via `--fields=summary`.

3. **Client secrets storage location**
   - What we know: Service account is stored via `service_account` in profile config
   - What's unclear: Where client_secret.json should live
   - Recommendation: Add `oauth_client_secret` field to ProfileConfig pointing to JSON file path, similar to `service_account`.

## Sources

### Primary (HIGH confidence)
- [Google OAuth Installed App Flow](https://googleapis.github.io/google-api-python-client/docs/oauth-installed.html) - OAuth flow documentation
- [google.oauth2.credentials](https://googleapis.dev/python/google-auth/latest/reference/google.oauth2.credentials.html) - Credential management
- [ChromaDB Metadata Filtering](https://docs.trychroma.com/docs/querying-collections/metadata-filtering) - Filter syntax
- [ChromaDB Cookbook FAQ](https://cookbook.chromadb.dev/faq/) - Distance to score conversion
- [SentenceTransformer.encode()](https://sbert.net/docs/package_reference/sentence_transformer/SentenceTransformer.html) - Embedding API
- [Google Drive API Scopes](https://developers.google.com/identity/protocols/oauth2/scopes) - Scope capabilities

### Secondary (MEDIUM confidence)
- [gcloud auth patterns](https://docs.cloud.google.com/docs/authentication/gcloud) - Token storage patterns verified against official docs

### Tertiary (LOW confidence)
- Filter parsing regex pattern - Standard practice but no authoritative source

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - Using Google's official libraries already in project
- Architecture: HIGH - Follows existing project patterns (profile-based, Typer CLI)
- OAuth flow: HIGH - Well-documented Google library
- Permission filtering: MEDIUM - Logic is straightforward but edge cases may exist
- Filter parsing: MEDIUM - Custom implementation, standard pattern

**Research date:** 2026-02-02
**Valid until:** 30 days (stable libraries, established patterns)
