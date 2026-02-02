# Phase 3: Content Extraction - Context

**Gathered:** 2026-02-02
**Status:** Ready for planning

<domain>
## Phase Boundary

Extract text content from Drive files (Google Docs, Sheets, Slides, PDF, DOCX), generate LLM summaries inline, and store summaries for embedding and search results. This phase pulls forward PROC-01 (LLM summaries) to avoid double-storing content.

**Formats covered:** Google Docs, Sheets, Slides, PDF, DOCX
**Not covered:** Images, videos (Phase 7 - Media Processing)

</domain>

<decisions>
## Implementation Decisions

### Extraction Strategy
- Use Drive Export API for Google Workspace files (Docs→text, Sheets→CSV, Slides→text)
- Download + local extraction for binary files (PDF, DOCX)
- Investigate Docling or similar for best-in-class extraction (user has had good results)
- Extraction runs as separate `gsift process` command, not during indexing
- All 5 formats (Docs, Sheets, Slides, PDF, DOCX) implemented in this phase

### Content Handling
- Extract full content (no truncation)
- Preserve structure as markdown (headings, lists, tables)
- Sheets: Combine all tabs with tab names as headers
- Slides: Preserve slide boundaries ("Slide 1:", "Slide 2:", etc.)
- Use library defaults for content extraction, adjust if needed
- Include alt-text from embedded images if available
- Document body only — skip comments and suggestions
- Sheets: Computed values only, not formulas
- Password-protected PDFs: Skip and mark as "extraction_failed: password protected"
- Scanned PDFs: Use extraction library's built-in OCR if available

### Error Behavior
- Transient errors (network, rate limits): Retry with exponential backoff (tenacity)
- Permanent errors (unsupported format, corrupt file): Mark failed and continue
- Unsupported MIME types: Mark as "unsupported" with reason
- `--retry-failed` flag on `gsift process` to retry failed files
- Optional file ID/URL argument to retry specific file, default retries all
- Wait for Phase 8 (incremental sync) to handle re-extraction of modified files
- Follow same output pattern as indexer (JSON default, --verbose for progress)

### Summarization (pulled from Phase 7)
- Generate LLM summary immediately after extraction
- Store only the summary, not full extracted content
- User-configurable LLM provider (Anthropic, OpenAI, local, etc.)
- Proportional summary length (short docs → short summary, long docs → longer)
- Include keywords/tags in summary for better search

### Storage
- Store summaries for search result display (OUT-03 requirement)
- Embeddings will be generated from summaries in Phase 4

### Claude's Discretion
- Schema location for summary (File column vs separate table)
- Exact extraction library choice (research Docling alternatives)
- Timeout handling for large files
- Whitespace/encoding normalization
- Metadata inclusion in extracted content
- Large file handling strategy

</decisions>

<specifics>
## Specific Ideas

- "I have had great luck with Docling conversions" — investigate current best-in-class for cheap, accurate, fast extraction
- Output pattern should match Phase 2 indexer for consistency
- Summaries should be useful for AI agents judging file relevance

</specifics>

<deferred>
## Deferred Ideas

- Image descriptions via vision model — Phase 7 (CONT-06)
- Video transcription/descriptions — Phase 7 (CONT-07)
- Modified file re-extraction — Phase 8 (incremental sync handles this)

</deferred>

---

*Phase: 03-content-extraction*
*Context gathered: 2026-02-02*
