# gsift

Semantic search for Google Drive. Index your Drive files, extract text, generate embeddings, and search with natural language.

## Features

- **Incremental indexing** - Change token-based sync, only fetches what's new
- **Multi-format extraction** - Documents (Docling), audio/video (Whisper), images (vision LLM)
- **LLM summarization** - Automatic summaries via litellm or Claude CLI
- **Vector search** - ChromaDB with sentence-transformers embeddings
- **Permission-aware** - Respects Drive sharing permissions in search results
- **Server mode** - HTTP API with Tailscale-only binding for security
- **Lightweight client** - Bash client using curl/jq for remote access
- **Profile support** - Multiple configurations for different Drive accounts
- **Cron-friendly** - One-line output mode for scheduled syncs

## Installation

```bash
pip install gsift

# Optional: GPU support, OCR, RAW images, server
pip install gsift[ocr]      # EasyOCR for scanned documents
pip install gsift[raw]      # RAW photo format support
pip install gsift[server]   # FastAPI server
pip install gsift[client]   # httpx client library
```

### Remote client only

Install on any machine with curl + jq:

```bash
curl -fsSL https://raw.githubusercontent.com/mjfork/gsift/master/scripts/install-client.sh | bash
```

This installs `gsift-client` and `gsearch` commands to `~/.local/bin/`.

## Quick Start

### 1. Create config

```bash
mkdir -p ~/.config/gsift
cat > ~/.config/gsift/config.yaml << 'EOF'
default_profile: default
profiles:
  default:
    oauth_client_secret: ~/.config/gsift/client_secret.json
    index:
      paths:
        - path: "root"  # My Drive root, or use folder ID/URL
EOF
```

### 2. Authenticate

```bash
gsift auth login        # Opens browser for OAuth
```

### 3. Build index

```bash
gsift index             # Crawl Drive and build file index
gsift process           # Extract text from files
gsift embed             # Generate embeddings
```

### 4. Search

```bash
gsift search "quarterly report"
gsift search "budget" --folder "/Finance"
gsift search "contracts" --type pdf --limit 10
```

## Configuration

Config file: `~/.config/gsift/config.yaml`

```yaml
# Require explicit --profile flag (default: false)
require_profile: false

# Default profile when --profile not specified
default_profile: default

profiles:
  default:
    # Authentication (choose one)
    service_account: ~/.config/gsift/service-account.json  # For shared drives
    oauth_client_secret: ~/.config/gsift/client_secret.json  # For personal Drive

    # Folders to index
    index:
      paths:
        - path: "root"                    # My Drive root
        - path: "1ABC123..."              # Folder ID
        - path: "https://drive.google.com/drive/folders/1ABC..."
          label: "Shared Projects"        # Optional label

    # LLM for summarization
    llm:
      provider: litellm                   # or "claude-cli"
      model: claude-sonnet-4-20250514
      temperature: 0.3

    # Embedding model
    embedding:
      model: sentence-transformers/all-MiniLM-L6-v2
      batch_size: 32                      # 32 for GPU, 8-16 for CPU
      device: null                        # null = auto-detect (cuda/mps/cpu)

    # Media processing
    media:
      enabled: true
      whisper_model: base                 # tiny/base/small/medium/large/turbo
      max_video_duration: 3600            # seconds
      vision:
        provider: litellm
        model: claude-sonnet-4-20250514
```

## Commands

### Indexing

```bash
gsift index                    # Incremental sync (uses change token)
gsift index --full             # Full re-index from scratch
gsift index --dry-run          # Preview changes without modifying
gsift index --resume           # Resume interrupted full crawl
```

### Processing

```bash
gsift process                  # Extract text from pending files
gsift process --retry-failed   # Retry previously failed extractions
```

### Embedding

```bash
gsift embed                    # Generate embeddings for processed files
gsift embed --retry-failed     # Retry previously failed embeddings
```

### Search

```bash
gsift search "query"                      # Basic search
gsift search "query" --limit 50           # More results
gsift search "query" --folder "/Projects" # Limit to folder
gsift search "query" --type pdf           # Filter by type
gsift search "query" --summary            # Include summaries
gsift search "query" --json               # JSON output
```

### Status & Info

```bash
gsift status                   # Index statistics
gsift doctor                   # Health check
gsift info <file_id>           # Details for specific file
gsift list                     # List indexed files
gsift list --folder "/path"    # List files in folder
```

### Authentication

```bash
gsift auth login               # OAuth for search (user identity)
gsift auth login-index         # OAuth for indexing (Drive access)
gsift auth logout              # Remove stored credentials
```

### Server

```bash
gsift serve                    # Start HTTP server (Tailscale only)
gsift serve --port 9000        # Custom port
gsift serve --install          # Install as systemd user service
gsift serve --uninstall        # Remove systemd service
```

## Server API

The server binds only to Tailscale IP (100.x.x.x) for security.

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| GET | `/search` | Search files |

### Search Parameters

```
GET /search?q=query&limit=25&offset=0&folder=/path&type=pdf&include_summary=true
```

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `q` | string | required | Search query |
| `limit` | int | 25 | Max results (1-100) |
| `offset` | int | 0 | Skip N results |
| `folder` | string | null | Limit to folder path |
| `type` | string | null | Filter by type |
| `include_summary` | bool | false | Include summaries |

### Example

```bash
curl "http://100.x.x.x:8080/search?q=budget+report&limit=10"
```

## Remote Client

After installing with the curl installer:

```bash
# Set server URL
export GSIFT_SERVER="http://100.x.x.x:8080"

# Search
gsift-client "quarterly report"
gsearch "budget"  # Alias

# With options
gsift-client --folder "/Finance" --type pdf "contracts"
gsift-client --json "invoices" | jq '.results[].name'
```

## Data Locations

```
~/.config/gsift/
├── config.yaml              # Configuration
├── client_secret.json       # OAuth client credentials
└── service-account.json     # Service account (if used)

~/.local/share/gsift/<profile>/
├── metadata.db              # SQLite file index
├── chroma/                  # Vector embeddings
├── tokens/
│   ├── search_token.json    # OAuth token for search
│   └── index_token.json     # OAuth token for indexing
├── change_token.json        # Drive incremental sync token
└── checkpoint.json          # Crawl resume state
```

## Scheduled Sync

Add to crontab for automatic updates:

```bash
# Every 15 minutes
*/15 * * * * /path/to/gsift --cron index && /path/to/gsift --cron process && /path/to/gsift --cron embed >> ~/.local/share/gsift/cron.log 2>&1
```

The `--cron` flag produces one-line summaries without progress bars.

## Architecture

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Google    │────▶│    Index    │────▶│   Process   │────▶│    Embed    │
│    Drive    │     │  (crawl)    │     │  (extract)  │     │  (vectors)  │
└─────────────┘     └─────────────┘     └─────────────┘     └─────────────┘
                           │                   │                   │
                           ▼                   ▼                   ▼
                    ┌─────────────────────────────────────────────────────┐
                    │                    metadata.db                       │
                    │  files, extracted_text, summaries, permissions       │
                    └─────────────────────────────────────────────────────┘
                                              │
                    ┌─────────────────────────┴─────────────────────────┐
                    │                     chroma/                        │
                    │              vector embeddings                     │
                    └───────────────────────────────────────────────────┘
                                              │
                                              ▼
                                      ┌─────────────┐
                                      │   Search    │
                                      │  (query)    │
                                      └─────────────┘
```

### Pipeline

1. **Index** - Crawls Drive, stores file metadata in SQLite
2. **Process** - Downloads files, extracts text (Docling for docs, Whisper for audio/video, vision LLM for images), generates summaries
3. **Embed** - Creates vector embeddings with sentence-transformers, stores in ChromaDB
4. **Search** - Encodes query, finds similar vectors, filters by permissions, returns results

### Supported File Types

| Category | Types |
|----------|-------|
| Documents | Google Docs, PDF, DOCX, PPTX, TXT, MD, HTML |
| Spreadsheets | Google Sheets, XLSX, CSV |
| Images | JPEG, PNG, GIF, WebP, HEIC, RAW (with `[raw]` extra) |
| Audio | MP3, WAV, M4A, OGG, FLAC |
| Video | MP4, MOV, AVI, MKV, WebM |

## Global Flags

```bash
gsift --profile work ...       # Use specific profile
gsift --json ...               # JSON output
gsift --verbose ...            # Debug logging
gsift --cron ...               # Cron mode (one-line output)
gsift --remote http://... ...  # Use remote server
gsift --version                # Show version
```

## Development

```bash
git clone https://github.com/mjfork/gsift.git
cd gsift
pip install -e ".[dev]"

# Run tests
pytest

# Lint
ruff check src/
mypy src/
```

## License

MIT
