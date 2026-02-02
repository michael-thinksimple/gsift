# Phase 4: Embeddings - Context

**Gathered:** 2026-02-02
**Status:** Ready for planning

<domain>
## Phase Boundary

Generate embeddings from extracted content and store in ChromaDB for semantic search. This phase adds embedding generation to the existing extraction pipeline and integrates with the ChromaDB vector store created in Phase 1.

</domain>

<decisions>
## Implementation Decisions

### Embedding Input Composition
- Embed combined: full path + filename + summary
- Full folder path included (entire hierarchy, not truncated)
- Claude decides the exact format for combining these elements

### Embedding Model Choice
- Local embedding model (sentence-transformers) — must be free, no API costs
- Claude picks the best free model balancing quality and performance
- GPU auto-detection: use CUDA/MPS if available, fall back to CPU
- Model name configurable in profile config (same pattern as LLMConfig)

### Pipeline Integration
- `gsift process --embed` does extract → summarize → embed in one pass
- `gsift embed` as standalone command for embedding already-summarized files
- Both options available for flexibility

### Batch Processing
- Retry transient errors (network, timeouts)
- Skip and continue for permanent failures (bad data, unsupported)
- Mark failed files with embedding_status for later retry
- Claude decides optimal batch size based on model/memory

### Re-embedding Triggers
- Re-embed when: summary changes, path changes, or name changes
- Detection via hash comparison (store hash of embedded text)
- `--force-embed` flag to ignore hashes and re-embed everything

### Claude's Discretion
- Exact format for combining path + name + summary
- Specific embedding model selection (within sentence-transformers)
- Batch size optimization
- How to handle embedding model changes (dimension mismatch)
- Whether to validate dimension against ChromaDB collection
- Old embedding cleanup strategy (replace vs delete-then-add)

</decisions>

<specifics>
## Specific Ideas

- Embedding should be essentially free to run repeatedly — that's why local model
- Hash-based change detection prevents unnecessary re-embedding
- Should feel like a natural extension of `gsift process`, not a separate workflow

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 04-embeddings*
*Context gathered: 2026-02-02*
