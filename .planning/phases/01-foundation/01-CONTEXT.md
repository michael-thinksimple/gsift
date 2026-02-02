# Phase 1: Foundation - Context

**Gathered:** 2026-02-01
**Status:** Ready for planning

<domain>
## Phase Boundary

Establish project structure with hostable architecture (library + thin CLI) and storage abstractions. This includes Python package scaffolding, storage interface definitions, SQLite and ChromaDB implementations, and CLI entry point with proper exit codes.

</domain>

<decisions>
## Implementation Decisions

### Configuration
- Location: XDG standard (`~/.config/gsift/`)
- Format: YAML
- Override chain: config file < env vars < CLI flags (full precedence)
- Secrets handling: Claude's discretion (secure defaults)

### Storage Location
- Data location: `~/.local/share/gsift/` (XDG data directory, separate from config)
- Multiple profiles supported: `~/.local/share/gsift/<profile>/`
- Default behavior: "default" profile exists for single-index feel
- Strict mode: `require_profile: true` in config.yaml forces explicit `--profile` selection

### Error Output
- Format: Match output mode (JSON if `--json` flag, human-readable otherwise)
- JSON error structure: Detailed with optional details field
  ```json
  {
    "error": {
      "code": "AUTH_FAILED",
      "message": "Service account authentication failed",
      "details": {"file": "/path/to/creds.json", "reason": "Invalid key format"}
    }
  }
  ```
- Exit codes: Simple (0 = success, 1 = failure)
- Progress/status: Silent by default, `--verbose` for opt-in progress to stderr

### Package Naming
- PyPI package: `gsift`
- CLI command: `gsift`
- Python import: `import gsift`
- Module organization: Layered subpackages (`gsift/core/`, `gsift/storage/`, `gsift/cli/`)
- Project layout: src layout (`src/gsift/`)

### Claude's Discretion
- Exact secrets handling implementation (env vars preferred, file permissions checked)
- Temp file handling
- Exact XDG fallback behavior on non-standard systems
- Internal error code naming conventions

</decisions>

<specifics>
## Specific Ideas

- XDG standard for directory layout (config in `~/.config/`, data in `~/.local/share/`)
- Agent-first design: silent by default, clean output, detailed JSON errors
- Profile system for multiple indexes / service accounts
- Name changed from "sift" to "gsift" (PyPI availability)

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 01-foundation*
*Context gathered: 2026-02-01*
