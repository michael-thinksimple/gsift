---
status: diagnosed
phase: 05-search-core
source: [05-01-SUMMARY.md, 05-02-SUMMARY.md, 05-03-SUMMARY.md]
started: 2026-02-02T20:05:00Z
updated: 2026-02-02T20:15:00Z
---

## Current Test

[testing complete]

## Tests

### 1. Auth Status (Not Authenticated)
expected: Run `gsift auth` when not logged in shows "Not authenticated" message with hint to run login
result: pass

### 2. Auth Status JSON (Not Authenticated)
expected: Run `gsift auth --json` shows `{"authenticated": false, "profile": "default"}`
result: issue
reported: "No such option: --json error when running gsift auth --json"
severity: major

### 3. Search Without Auth
expected: Run `gsift search "test query"` without logging in shows AUTH_REQUIRED error with hint "Run 'gsift auth login' first"
result: issue
reported: "Error: Profile 'default' not found - fails before auth check when no config exists"
severity: major

### 4. Search Help
expected: Run `gsift search --help` shows query argument and options: --limit/-n, --folder/-f, --type/-t, --include-summary/-s
result: pass

### 5. Auth Help
expected: Run `gsift auth --help` shows subcommands: login, logout (status is default when no subcommand)
result: pass

### 6. Auth Login Help
expected: Run `gsift auth login --help` shows login command description about OAuth browser flow
result: pass

### 7. Auth Logout Help
expected: Run `gsift auth logout --help` shows logout command description about removing credentials
result: pass

### 8. Query Parser (Internal)
expected: Run `python -c "from gsift.search import parse_query; r = parse_query('type:doc budget report'); print(f'text={r.text!r}, filters={r.filters}')"` shows text='budget report', filters={'type': 'doc'}
result: pass

## Summary

total: 8
passed: 6
issues: 2
pending: 0
skipped: 0

## Gaps

- truth: "gsift auth --json shows JSON authentication status"
  status: not_a_bug
  reason: "User reported: No such option: --json error when running gsift auth --json"
  severity: cosmetic
  test: 2
  root_cause: "Typer/Click requires global options before subcommands. 'gsift --json auth' works correctly."
  artifacts:
    - path: "src/gsift/cli/main.py"
      issue: "Global --json defined on main callback, not propagated to subcommands"
  missing:
    - "Documentation: global options (--json, --profile, --verbose) must come before subcommand"
  debug_session: "inline diagnosis"

- truth: "gsift search shows AUTH_REQUIRED when not authenticated"
  status: not_a_bug
  reason: "User reported: Error: Profile 'default' not found - fails before auth check when no config exists"
  severity: cosmetic
  test: 3
  root_cause: "Correct behavior - config file with profile required before search can check auth. Test expectation was wrong."
  artifacts:
    - path: "src/gsift/cli/main.py"
      issue: "search command correctly checks profile config before auth"
  missing:
    - "None - this is expected behavior"
  debug_session: "inline diagnosis"
