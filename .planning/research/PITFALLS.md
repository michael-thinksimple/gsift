# Pitfalls Research

**Domain:** Google Drive Semantic Search CLI (sift)
**Researched:** 2026-02-01
**Confidence:** HIGH (Google official docs) / MEDIUM (community patterns)

---

## Critical Pitfalls

### Pitfall 1: Permission Filtering Bypass Leading to Data Leakage

**What goes wrong:**
Search returns documents the querying user should not have access to. This is the highest-stakes failure mode for sift since incorrect permission filtering is a security vulnerability, not just a bug.

**Why it happens:**
- Permissions are cached at index time but change in real-time on Drive
- Group membership expansions are not tracked (user joins a group that has access)
- Shared Drive inherited permissions are complex and easy to model incorrectly
- "Anyone with the link" permissions are implicit and easy to miss
- Permission inheritance in My Drive can be overridden at child level; shared drives cannot

**How to avoid:**
1. **Always filter at query time against live permissions** - never trust cached ACLs for security decisions
2. **Use `permissions.list` with pagination** for shared drives (permissions not returned with files)
3. **Model three permission sources separately:** direct grants, inherited from parent, group memberships
4. **Test edge cases explicitly:** user removed from group, file moved between folders, shared drive membership revoked
5. **Consider a "fail closed" design** - if permission check fails, exclude the document

**Warning signs:**
- Unit tests only cover simple single-user scenarios
- No integration tests with actual Drive API permission checks
- Permission model doesn't distinguish My Drive vs Shared Drive inheritance rules
- No test for "user removed from group still sees results"

**Phase to address:**
Phase 1 (Core Indexing) must define permission model correctly. Phase 2 (Search) must implement query-time filtering. Both are load-bearing for security.

---

### Pitfall 2: Stale Embeddings After Document Updates

**What goes wrong:**
Document content changes on Drive, but the vector embedding remains based on old content. Search returns document but summary/embedding is misleading or wrong.

**Why it happens:**
- Batch indexing runs periodically, not in real-time
- `changes.list` API used incorrectly (token expiration, missed deltas)
- Only checking file modified time, missing content-changing edits in Google Docs
- No mechanism to detect embedding staleness

**How to avoid:**
1. **Implement proper incremental sync using Changes API**
   - Store `startPageToken` after initial sync
   - Call `changes.list` with stored token on each sync
   - Handle token rejection gracefully (full re-index)
2. **Track document content hash, not just modifiedTime**
   - Google Docs can update without modifiedTime changing in some cases
   - Use `md5Checksum` for binary files, version tracking for Google Docs
3. **Add `indexed_at` timestamp to vector records** for debugging
4. **Consider TTL-based re-embedding** for frequently-changing docs

**Warning signs:**
- No delta sync implementation (full re-index every time)
- Sync logs don't show "X documents updated, Y documents unchanged"
- No mechanism to force re-index of specific documents
- Users report "I updated the doc but search still shows old content"

**Phase to address:**
Phase 1 (Core Indexing) for initial sync, Phase 3 (Production Hardening) for robust incremental sync and change detection.

---

### Pitfall 3: Rate Limit Exhaustion During Bulk Indexing

**What goes wrong:**
Initial indexing of a large Drive (10k+ files) hits rate limits, causing incomplete indexes, failed syncs, or accounts being temporarily blocked.

**Why it happens:**
- Default quotas are generous but finite: 12,000 queries per 60 seconds per user
- Each file requires multiple API calls: `files.list` + `files.get` (metadata) + content export + `permissions.list`
- Naive implementations make parallel requests without throttling
- No exponential backoff on 429/403 errors
- Shared drives with deep folder hierarchies multiply API calls

**How to avoid:**
1. **Implement exponential backoff with jitter** (Google's recommended pattern)
   - Wait `min((2^n + random_ms), max_backoff)` on rate limit errors
   - Random jitter prevents thundering herd
2. **Batch requests where possible** (but note: batch has its own limits)
3. **Track and respect per-user vs per-project quotas separately**
4. **Use adaptive rate limiting** - slow down before hitting limits
5. **Paginate `files.list` properly** - max 1000 results per page, use `nextPageToken`
6. **Consider domain-wide delegation with user impersonation** to distribute load across users

**Warning signs:**
- Indexing large accounts takes hours or fails midway
- Logs show frequent 429/403 errors
- No retry logic visible in code
- Fixed delay between requests instead of adaptive backoff

**Phase to address:**
Phase 1 (Core Indexing) - rate limiting is table stakes for any Drive API integration.

---

### Pitfall 4: Embedding Model Dimension Mismatch on Upgrade

**What goes wrong:**
After upgrading embedding model (e.g., OpenAI text-embedding-ada-002 to text-embedding-3-small), existing vectors have different dimensions than new vectors, causing search failures or corrupted results.

**Why it happens:**
- Different embedding models produce different vector dimensions (1536 vs 3072 vs 256)
- Vector database collections are created with fixed dimension
- No migration path planned when embedding model changes
- Silent failures: database may accept wrong-dimension vectors in some configurations

**How to avoid:**
1. **Store embedding model identifier with each vector record**
2. **Include model version in collection/index naming** (e.g., `docs_ada002`, `docs_embed3`)
3. **Plan migration strategy upfront:**
   - Option A: Re-embed all documents on model change
   - Option B: Maintain parallel indexes during transition
   - Option C: Use models with configurable output dimensions
4. **Validate vector dimensions on insert** - fail loudly on mismatch
5. **Document the current embedding model in schema/config**

**Warning signs:**
- No embedding model recorded in database schema
- Vector dimension hardcoded in multiple places
- No test for "what happens if embedding dimension changes"
- Collection created with generic name like "documents"

**Phase to address:**
Phase 1 (Core Indexing) - schema design must include model versioning from the start.

---

### Pitfall 5: OAuth Token Expiration Breaking Long-Running Indexing

**What goes wrong:**
Access token expires mid-indexing (tokens last 1 hour). Operations fail partway through, leaving index in inconsistent state.

**Why it happens:**
- OAuth access tokens expire after 1 hour
- Refresh token may also be revoked (password change, admin action, 7-day "Testing" mode limit)
- No proactive token refresh before expiration
- Token refresh race conditions in concurrent operations

**How to avoid:**
1. **Proactively refresh tokens** before they expire (check expiry, refresh at 50-55 minutes)
2. **Handle `invalid_grant` errors gracefully** - mark account as needing re-auth
3. **For service accounts:** tokens auto-refresh, but monitor for `FAILED_PRECONDITION` errors
4. **Store refresh tokens securely** - don't hardcode
5. **Implement checkpoint/resume for long operations** - don't lose progress on token failure
6. **For "Testing" mode apps:** tokens revoke after 7 days - publish app or use service account

**Warning signs:**
- Indexing jobs fail after exactly ~1 hour
- Logs show "Token has been expired or revoked" errors
- No token refresh logic in code
- Users report needing to re-authenticate frequently

**Phase to address:**
Phase 1 (Core Indexing) for basic token handling, Phase 3 (Production) for robust refresh and recovery.

---

### Pitfall 6: Service Account Domain-Wide Delegation Security Exposure

**What goes wrong:**
Service account with domain-wide delegation can impersonate ANY user in the domain, including admins. If service account key is compromised, attacker has full domain access.

**Why it happens:**
- Domain-wide delegation is powerful by design
- Service account keys don't expire by default
- Keys stored in code repos, environment variables, or insecure locations
- No audit trail of service account impersonation
- IT/Security teams may not understand delegation scope

**How to avoid:**
1. **Minimize delegation scopes** - only request the OAuth scopes actually needed
   - Use `https://www.googleapis.com/auth/drive.readonly` not `https://www.googleapis.com/auth/drive`
2. **Rotate service account keys regularly** - set calendar reminders
3. **Store keys in secret managers** (GCP Secret Manager, Vault, etc.)
4. **Enable multi-party approval** for delegation changes
5. **Monitor service account activity** in Cloud Audit Logs
6. **Consider alternatives to delegation** where possible:
   - Direct service account access to shared drives
   - User OAuth consent flow

**Warning signs:**
- Service account has `https://www.googleapis.com/auth/drive` (full access) scope
- Keys stored in git repo or plain environment files
- No key rotation schedule
- No monitoring/alerting on service account activity

**Phase to address:**
Phase 0 (Setup/Auth) must establish secure key management. Phase 3 (Production) should add monitoring.

---

## Technical Debt Patterns

Shortcuts that seem reasonable but create long-term problems.

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Cache permissions at index time only | Faster queries, simpler code | Security bypass if permissions change | Never for security-critical use cases |
| Skip pagination for `files.list` | Simpler code | Misses files beyond first 1000 | Only for guaranteed-small folders |
| Fixed chunk size for all documents | Easy to implement | Poor search quality for varied content | MVP only, must revisit |
| Single embedding model hardcoded | Faster development | Painful migration when models improve | MVP only with migration plan |
| Full re-index on any change | Simpler than delta sync | Doesn't scale beyond 1000s of files | Development/testing only |
| Store OAuth tokens in plaintext | Quick local development | Security incident waiting to happen | Never in production |

---

## Integration Gotchas

Common mistakes when connecting to external services.

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| Google Drive API | Not setting `supportsAllDrives=true` | Always include for shared drive compatibility |
| Google Drive API | Expecting permissions in file response for shared drives | Use `permissions.list` with pagination |
| Google Drive API | Using `files.list` without `pageToken` handling | Always loop until `nextPageToken` is absent |
| Google Drive API | Trusting `modifiedTime` for Google Docs | Use revision tracking; Docs can update without modifiedTime change |
| Vector DB (Pinecone/Chroma) | Not validating vector dimensions on insert | Explicitly validate or use schema enforcement |
| Vector DB | Assuming immediate consistency after upsert | Build in eventual consistency handling or use sync writes |
| OpenAI Embeddings | Using wrong model dimension parameter | Validate dimension matches DB schema |
| LLM Summarization | Sending full large documents | Chunk documents, summarize chunks, then summarize summaries |

---

## Performance Traps

Patterns that work at small scale but fail as usage grows.

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| N+1 API calls per file | Indexing takes hours | Batch metadata fetches, parallel with rate limiting | >1000 files |
| In-memory permission cache | Memory exhaustion | Use database/cache with TTL | >10,000 permission entries |
| Synchronous embedding generation | Indexing blocks for minutes per batch | Async/background job queue | >100 files to embed |
| pgvector HNSW index on production DB | 10+ GB RAM spike during index build | Dedicated vector DB or scheduled maintenance windows | >100,000 vectors |
| No index on permission lookup | Query latency spikes | Index user_id/permission columns | >1000 concurrent users |
| Full document in vector payload | Large vector DB, slow queries | Store document ID only, fetch content separately | >10,000 documents |

---

## Security Mistakes

Domain-specific security issues beyond general web security.

| Mistake | Risk | Prevention |
|---------|------|------------|
| Caching permissions longer than session | User sees docs after access revoked | Query-time permission validation, not just index-time |
| Logging document content in debug mode | Data exfiltration via logs | Structured logging with content redaction |
| Returning full document content in search results | Over-exposure of sensitive data | Return snippets/summaries only, require explicit fetch |
| Service account key in git history | Full domain compromise if repo leaks | Use secret managers, scan git history, rotate keys |
| Trusting client-provided user identity | Impersonation attacks | Validate OAuth tokens server-side |
| Not validating redirect URIs | OAuth hijacking | Strict redirect URI validation |
| Overly broad OAuth scopes | Excess access if token leaked | Request minimum necessary scopes |

---

## UX Pitfalls

Common user experience mistakes in this domain.

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| No progress feedback during indexing | User thinks it's broken | Stream progress updates, ETA estimates |
| Search returns outdated content | User loses trust in results | Show "last indexed" timestamp, offer re-index |
| No explanation for empty results | User confused why doc not found | "No results" vs "doc not indexed" vs "no permission" |
| Returning too many results | Information overload | Default limit with pagination, relevance sorting |
| Inconsistent JSON output format | Breaks AI agent integrations | Strict schema, version API responses |
| Silent permission denials | User doesn't know doc exists | Indicate "X results hidden due to permissions" |

---

## "Looks Done But Isn't" Checklist

Things that appear complete but are missing critical pieces.

- [ ] **Indexing "works":** But does it handle shared drives? Files with no extension? Google Docs/Sheets/Slides? Shortcuts?
- [ ] **Search "works":** But what about queries with special characters? Empty queries? Very long queries? Queries that match metadata but not content?
- [ ] **Permissions "work":** But what about nested groups? External users? "Anyone with link"? Pending access requests? Expired shares?
- [ ] **OAuth "works":** But what about token refresh? Multiple accounts? Revoked permissions? Testing mode 7-day expiration?
- [ ] **Rate limiting "works":** But is it tested at scale? Does it handle burst traffic? Does backoff jitter prevent thundering herd?
- [ ] **Vector search "works":** But what about dimension validation? Index rebuild scenarios? Model upgrade path?

---

## Recovery Strategies

When pitfalls occur despite prevention, how to recover.

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Permission leakage discovered | HIGH | Audit access logs, re-index with correct model, notify affected users |
| Embedding model dimension mismatch | MEDIUM | Create new collection, re-embed all documents, migrate queries |
| Rate limit permanent block | MEDIUM | Request quota increase from Google, implement proper backoff, wait 24h |
| Service account key compromised | HIGH | Revoke key immediately, rotate to new key, audit logs for unauthorized access |
| Stale index discovered | LOW | Force full re-index, implement proper change tracking |
| OAuth token permanently revoked | LOW | Guide user through re-auth flow, restore state from checkpoint |
| Corrupted vector index | MEDIUM | Drop and recreate index, re-embed all documents |

---

## Pitfall-to-Phase Mapping

How roadmap phases should address these pitfalls.

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| Permission filtering bypass | Phase 1 (model) + Phase 2 (query filter) | Integration tests with actual Drive API, permission edge case suite |
| Stale embeddings | Phase 1 (change tracking) + Phase 3 (robust sync) | Test: modify doc, verify embedding updates within SLA |
| Rate limit exhaustion | Phase 1 (backoff implementation) | Load test: index 10k file account without rate limit errors |
| Embedding dimension mismatch | Phase 1 (schema design) | Migration test: change model, verify clean upgrade path |
| OAuth token expiration | Phase 1 (refresh logic) | Test: run 2+ hour indexing job without auth failures |
| Service account exposure | Phase 0 (setup) + Phase 3 (monitoring) | Security audit: key storage, scope minimization, audit logs |
| Chunking quality issues | Phase 2 (search tuning) | Relevance testing: known queries return expected docs |

---

## Sources

### Official Documentation (HIGH confidence)
- [Google Drive API Usage Limits](https://developers.google.com/workspace/drive/api/guides/limits) - Rate limits, quotas, error codes
- [Shared Drives API Differences](https://developers.google.com/workspace/drive/api/guides/shared-drives-diffs) - Permission handling differences
- [Managing Changes](https://developers.google.com/workspace/drive/api/guides/manage-changes) - Incremental sync patterns
- [Domain-Wide Delegation Best Practices](https://support.google.com/a/answer/14437356) - Service account security
- [OAuth 2.0 for Google APIs](https://developers.google.com/identity/protocols/oauth2) - Token handling

### Community Patterns (MEDIUM confidence)
- [Google OAuth Token Revocation Troubleshooting](https://nango.dev/blog/google-oauth-invalid-grant-token-has-been-expired-or-revoked) - Token refresh edge cases
- [Chunking Strategies for RAG](https://stackoverflow.blog/2024/12/27/breaking-up-is-hard-to-do-chunking-in-rag-applications/) - Chunking pitfalls
- [RAG Pitfalls Overview](https://www.nb-data.com/p/23-rag-pitfalls-and-how-to-fix-them) - Common RAG failures
- [Vector Dimension Mismatch](https://medium.com/@epappas/dealing-with-vector-dimension-mismatch-my-experience-with-openai-embeddings-and-qdrant-vector-20a6e13b6d9f) - Embedding migration
- [The Case Against pgvector](https://alex-jacobs.com/posts/the-case-against-pgvector/) - Production vector DB challenges
- [Domain-Wide Delegation Security Risks](https://unit42.paloaltonetworks.com/critical-risk-in-google-workspace-delegation-feature/) - Security analysis

### Permission/ACL Patterns (MEDIUM confidence)
- [Inherited Permissions Explained](https://florbs.io/blogs/inherited-permissions-in-google-drive-explained) - Inheritance model
- [Azure Search Security Filter Pattern](https://learn.microsoft.com/en-us/azure/search/search-security-trimming-for-azure-search) - Query-time filtering pattern

---
*Pitfalls research for: Google Drive Semantic Search CLI (sift)*
*Researched: 2026-02-01*
