# Phase 7: Media Processing - Context

**Gathered:** 2026-02-03
**Status:** Ready for planning

<domain>
## Phase Boundary

Generate searchable descriptions for images and videos stored in Google Drive, so AI agents can find media files via semantic search. This extends the existing extraction/summarization pipeline to handle media file types.

</domain>

<decisions>
## Implementation Decisions

### Image Description Style
- Comprehensive descriptions: objects, people, text/OCR, scene context, colors, layout
- Prioritize OCR text extraction — screenshots, documents, whiteboards should have visible text searchable
- Description length: 1-2 paragraphs, detailed enough for good search
- Context-aware prompts: use filename/path to inform description (e.g., "Marketing team Q3 review meeting...")
- Describe people generically ("a woman presenting") — no identification
- Note image quality issues when relevant (blurry, dark, corrupt)
- For document-like images (scans, PDFs as images): prioritize text extraction over visual description

### Video Processing Approach
- Primary strategy: Audio transcription (not frame sampling)
- Include timestamps in transcriptions — useful for long videos
- Long video handling: Claude's discretion on full transcription vs summary
- Silent/music-only videos: Claude's discretion on fallback approach

### Supported Formats
- Images: All formats including HEIC, TIFF, RAW (not just web formats)
- Videos: Common formats only — MP4, MOV, AVI, WebM
- Google Photos in Drive: Process like regular images
- Animated GIFs: Note it's animated + describe key frames (not just first frame)

### Cost/Quality Tradeoffs
- Vision model: User-configurable via LiteLLM (same pattern as LLMConfig) — allows any provider
- Large files: Still process them (don't exclude from search), but Claude can use simpler approach for very large files
- Transcription: Local Whisper model (not cloud API)
- Processing mode: Batch only (fits existing `gsift process` flow)
- Rate limits: Use existing limits from text processing
- Error handling: Retry transient errors (network, rate limits), fail permanently on unsupported format or corrupt files
- Config toggle: Allow disabling media processing entirely via config

### Claude's Discretion
- Screenshot handling approach
- Exact Whisper model size/configuration
- How to handle very large files while still making them searchable
- Fallback for silent videos

</decisions>

<specifics>
## Specific Ideas

- Media descriptions feed into the same embedding pipeline as text summaries — path + name + description for embedding
- Follow existing LiteLLM pattern for vision model configuration
- Integrate with existing `gsift process` command, not a separate command

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 07-media-processing*
*Context gathered: 2026-02-03*
