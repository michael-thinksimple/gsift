# Phase 3: Content Extraction - Research

**Researched:** 2026-02-02
**Domain:** Document text extraction, LLM summarization, Google Drive export
**Confidence:** HIGH

## Summary

This phase implements content extraction from five document formats (Google Docs, Sheets, Slides, PDF, DOCX) followed by LLM summarization. The research confirms a two-tier extraction strategy: Google Drive Export API for Workspace files and Docling for binary formats (PDF, DOCX). This aligns with the user's positive experience with Docling.

The standard approach uses the Drive Export API to get plain text/CSV from Google Workspace files, then Docling (v2.71.0) for PDF and DOCX extraction with built-in OCR support. LiteLLM (v1.81.6) provides provider-agnostic LLM access for summarization, supporting 100+ providers including Anthropic, OpenAI, and local Ollama.

Key architectural decisions: summaries should be stored as a new `summary` column on the File model rather than a separate table, Google Sheets require the Sheets API (not just Drive export) to get all tabs, and the existing tenacity retry patterns from Phase 2 should be reused for both extraction and LLM calls.

**Primary recommendation:** Use Docling for PDF/DOCX with EasyOCR backend, Drive Export API for Workspace files, Google Sheets API via gspread for multi-tab export, and LiteLLM for provider-agnostic summarization.

## Standard Stack

The established libraries/tools for this domain:

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| docling | 2.71.0 | PDF/DOCX/PPTX extraction to markdown | IBM-backed, unified output format, built-in OCR, MIT license |
| litellm | 1.81.6 | Multi-provider LLM access | 100+ providers, unified API, async support, MIT license |
| gspread | 6.1.2 | Google Sheets API access | Get all tabs/worksheets, mature library |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| google-api-python-client | >=2.180.0 | Drive Export API | Already in project, export Workspace files |
| tenacity | >=8.0.0 | Retry with backoff | Already in project, reuse existing patterns |
| easyocr | (optional) | OCR for scanned PDFs | Install via `pip install docling[easyocr]` |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Docling | PyMuPDF + python-docx | More manual integration, no unified format |
| Docling | Unstructured | Heavier, designed for RAG chunking not raw extraction |
| LiteLLM | Direct provider SDKs | Vendor lock-in, different APIs per provider |
| gspread | Drive Export API | Drive export only gets first sheet as CSV |

**Installation:**
```bash
# Add to pyproject.toml dependencies
pip install docling litellm gspread

# For OCR support (scanned PDFs)
pip install docling[easyocr]
```

## Architecture Patterns

### Recommended Project Structure
```
src/gsift/
├── extraction/           # New module for this phase
│   ├── __init__.py
│   ├── extractor.py      # Main ContentExtractor class
│   ├── workspace.py      # Google Workspace file export
│   ├── binary.py         # PDF/DOCX via Docling
│   └── summarizer.py     # LLM summarization logic
├── storage/
│   └── models.py         # Add summary column to File model
└── cli/
    └── main.py           # Add 'process' command
```

### Pattern 1: Two-Tier Extraction Strategy
**What:** Separate handlers for Google Workspace files (API export) vs binary files (local extraction)
**When to use:** Always - these are fundamentally different extraction paths
**Example:**
```python
# Source: User decisions + Google API docs
WORKSPACE_MIME_TYPES = {
    "application/vnd.google-apps.document": "text/plain",      # Docs -> text
    "application/vnd.google-apps.spreadsheet": None,           # Sheets -> gspread
    "application/vnd.google-apps.presentation": "text/plain",  # Slides -> text
}

BINARY_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

async def extract_content(file: File) -> ExtractionResult:
    if file.mime_type in WORKSPACE_MIME_TYPES:
        return await extract_workspace(file)
    elif file.mime_type in BINARY_MIME_TYPES:
        return await extract_binary(file)
    else:
        return ExtractionResult(status="unsupported", reason=f"MIME type: {file.mime_type}")
```

### Pattern 2: Provider-Agnostic LLM Summarization
**What:** Use LiteLLM to abstract provider choice, configure via environment/config
**When to use:** All summarization calls
**Example:**
```python
# Source: LiteLLM docs
from litellm import acompletion
import os

async def generate_summary(content: str, model: str = None) -> str:
    """Generate summary using configured LLM provider."""
    # Model from config or env, e.g., "anthropic/claude-3-haiku-20240307"
    model = model or os.environ.get("GSIFT_LLM_MODEL", "anthropic/claude-3-haiku-20240307")

    # Proportional summary length
    content_len = len(content)
    if content_len < 1000:
        max_tokens = 100
    elif content_len < 10000:
        max_tokens = 300
    else:
        max_tokens = 500

    response = await acompletion(
        model=model,
        messages=[{
            "role": "user",
            "content": f"""Summarize this document concisely. Include:
1. Main topic/purpose (1 sentence)
2. Key points (2-4 bullets)
3. Keywords/tags for search (comma-separated)

Document:
{content[:50000]}"""  # Truncate for context window
        }],
        max_tokens=max_tokens,
    )
    return response.choices[0].message.content
```

### Pattern 3: Google Sheets Multi-Tab Export
**What:** Use gspread + Sheets API to get all tabs, combine with headers
**When to use:** Google Sheets extraction
**Example:**
```python
# Source: gspread docs + user requirement
import gspread

def extract_sheets_content(file_id: str, credentials) -> str:
    """Extract all tabs from Google Sheet, combined with tab names as headers."""
    gc = gspread.service_account_from_dict(credentials)
    spreadsheet = gc.open_by_key(file_id)

    content_parts = []
    for worksheet in spreadsheet.worksheets():
        content_parts.append(f"## {worksheet.title}\n")

        # Get all values as 2D list
        values = worksheet.get_all_values()
        if not values:
            content_parts.append("(empty sheet)\n")
            continue

        # Convert to markdown table
        header = values[0]
        content_parts.append("| " + " | ".join(header) + " |")
        content_parts.append("| " + " | ".join(["---"] * len(header)) + " |")
        for row in values[1:]:
            content_parts.append("| " + " | ".join(row) + " |")
        content_parts.append("")

    return "\n".join(content_parts)
```

### Pattern 4: Processing Status Tracking
**What:** Update ProcessingStatus model to track extraction and summarization
**When to use:** Every file processing operation
**Example:**
```python
# Reuse existing ProcessingStatus model from Phase 2
# Status values: "pending", "extracting", "summarizing", "completed", "failed"
# Add error_type field for failure categorization

class ProcessingStatus(Base):
    file_id: Mapped[str] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(default="pending")
    error_message: Mapped[Optional[str]]
    error_type: Mapped[Optional[str]]  # "transient", "permanent", "unsupported"
    attempts: Mapped[int] = mapped_column(default=0)
    extracted_at: Mapped[Optional[datetime]]
    summarized_at: Mapped[Optional[datetime]]
```

### Anti-Patterns to Avoid
- **Storing full extracted content:** Decision is to store only summaries, not full text (saves storage, embeddings from summaries in Phase 4)
- **Synchronous extraction in CLI:** Use async for better throughput when processing many files
- **Single retry logic:** Reuse tenacity patterns from indexer, don't create new retry mechanisms
- **Hardcoded LLM provider:** Always use LiteLLM for provider abstraction

## Don't Hand-Roll

Problems that look simple but have existing solutions:

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| PDF text extraction | PyPDF2 + layout parsing | Docling | Handles tables, columns, OCR, 50k+ GitHub stars |
| DOCX extraction | xml.etree traversal | Docling | Preserves structure, handles complex formatting |
| Multi-provider LLM | Provider-specific SDKs | LiteLLM | 100+ providers, unified errors, async support |
| Retry with backoff | Custom retry loops | tenacity | Already in project, jitter prevents thundering herd |
| Google Sheets tabs | Drive API CSV export | gspread | Drive export only gets first sheet |
| Scanned PDF OCR | pytesseract integration | Docling[easyocr] | Integrated, auto-detects scanned pages |

**Key insight:** Document extraction looks simple but edge cases (tables, multi-column, scanned images, password protection) make custom solutions fragile. Docling handles these uniformly.

## Common Pitfalls

### Pitfall 1: Drive Export 10MB Limit
**What goes wrong:** Large Google Docs/Slides fail export with 403 or truncated content
**Why it happens:** Google Drive Export API has hard 10MB limit on exported content
**How to avoid:** For very large files, may need to use Google Docs API to fetch sections; for most files, 10MB is sufficient (covers 99%+ of documents)
**Warning signs:** Files over 5MB in Drive, error responses from export

### Pitfall 2: Google Sheets CSV Only Exports First Tab
**What goes wrong:** Multi-tab spreadsheets lose all but first tab
**Why it happens:** Drive Export API CSV format only includes first sheet
**How to avoid:** Use gspread with Sheets API to iterate all worksheets
**Warning signs:** `text/csv` MIME type in export, spreadsheet with multiple tabs

### Pitfall 3: Password-Protected PDFs
**What goes wrong:** Extraction fails silently or crashes
**Why it happens:** Encrypted PDFs require password to access content
**How to avoid:** Check `needs_pass` attribute before extraction, mark as "extraction_failed: password protected"
**Warning signs:** PyMuPDF returns `needs_pass = True`
```python
# Detection pattern (PyMuPDF/fitz under the hood)
import fitz
doc = fitz.open(pdf_path)
if doc.needs_pass:
    return ExtractionResult(status="failed", reason="password protected")
```

### Pitfall 4: Scanned PDFs Without OCR
**What goes wrong:** Extraction returns empty or minimal text
**Why it happens:** Text is in images, not PDF text layer
**How to avoid:** Install Docling with OCR extra (`docling[easyocr]`), enable OCR in pipeline options
**Warning signs:** PDF renders correctly but extraction is mostly empty

### Pitfall 5: LLM Rate Limits During Batch Processing
**What goes wrong:** Summarization fails for many files, rate limit errors
**Why it happens:** Processing hundreds of files exceeds provider rate limits
**How to avoid:** Use tenacity with exponential backoff for LLM calls, consider batching
**Warning signs:** 429 errors from LLM provider

### Pitfall 6: Docling Timeout on Large PDFs
**What goes wrong:** Large PDFs (100+ pages) hang or timeout
**Why it happens:** Default 60s timeout, complex PDFs need more time
**How to avoid:** Set max_num_pages for very large files, consider chunking, or increase timeout
**Warning signs:** Files over 100 pages, processing takes >60s

## Code Examples

Verified patterns from official sources:

### Google Drive Export API
```python
# Source: Google Drive API docs
def export_workspace_file(service, file_id: str, mime_type: str) -> bytes:
    """Export Google Workspace file to specified MIME type.

    MIME type mappings:
    - Docs: text/plain, text/markdown (v2.71+), application/pdf
    - Slides: text/plain, application/pdf
    - Sheets: text/csv (first sheet only)
    """
    return service.files().export(
        fileId=file_id,
        mimeType=mime_type
    ).execute()
```

### Docling PDF/DOCX Extraction
```python
# Source: Docling GitHub + official docs
from docling.document_converter import DocumentConverter

def extract_with_docling(file_path: str) -> str:
    """Extract content from PDF or DOCX using Docling."""
    converter = DocumentConverter()
    result = converter.convert(file_path)

    if result.status != "success":
        raise ExtractionError(f"Docling failed: {result.errors}")

    # Export to markdown preserves structure
    return result.document.export_to_markdown()
```

### Docling with OCR Configuration
```python
# Source: Docling docs + GitHub issues
from docling.document_converter import DocumentConverter, PdfPipelineOptions
from docling.datamodel.pipeline_options import EasyOcrOptions

def extract_with_ocr(file_path: str) -> str:
    """Extract from scanned PDF with OCR enabled."""
    ocr_options = EasyOcrOptions(force_full_page_ocr=True)
    pipeline_options = PdfPipelineOptions(ocr_options=ocr_options)

    converter = DocumentConverter(
        format_options={"pdf": pipeline_options}
    )
    result = converter.convert(file_path)
    return result.document.export_to_markdown()
```

### LiteLLM Async Completion
```python
# Source: LiteLLM docs
from litellm import acompletion
from tenacity import retry, wait_random_exponential, stop_after_attempt

@retry(
    wait=wait_random_exponential(multiplier=1, min=1, max=60),
    stop=stop_after_attempt(5),
)
async def summarize_content(content: str, model: str) -> str:
    """Generate summary with retry on rate limits."""
    response = await acompletion(
        model=model,
        messages=[{"role": "user", "content": f"Summarize:\n{content}"}],
        max_tokens=500,
    )
    return response.choices[0].message.content
```

### gspread All Worksheets
```python
# Source: gspread docs
import gspread

def get_all_sheet_content(spreadsheet_id: str, creds_dict: dict) -> dict:
    """Get content from all worksheets in a spreadsheet."""
    gc = gspread.service_account_from_dict(creds_dict)
    spreadsheet = gc.open_by_key(spreadsheet_id)

    all_content = {}
    for ws in spreadsheet.worksheets():
        all_content[ws.title] = ws.get_all_values()

    return all_content
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| PyPDF2 + pdfplumber | Docling unified extraction | 2025+ | Single library handles all formats with better quality |
| Provider-specific SDKs | LiteLLM gateway | 2024+ | Vendor-agnostic, easy provider switching |
| Drive Export for Sheets | Sheets API + gspread | Always needed | Multi-tab support requires Sheets API |
| Tesseract CLI | EasyOCR/RapidOCR via Docling | 2024+ | Better accuracy, Python-native, multi-language |

**Deprecated/outdated:**
- PyPDF2 for complex layouts: Use Docling or PyMuPDF for better table/structure handling
- Direct OpenAI SDK for all LLM needs: Use LiteLLM for provider flexibility
- Google Drive CSV export for Sheets: Only gets first tab

## Open Questions

Things that couldn't be fully resolved:

1. **Docling Memory Usage on Large Files**
   - What we know: Large PDFs (100+ pages) can spike to 3-4GB RAM
   - What's unclear: Exact limits, best chunking strategy
   - Recommendation: Set conservative `max_num_pages=100`, process in chunks if needed

2. **gspread Service Account Auth Pattern**
   - What we know: gspread needs Sheets API scope, different from Drive read-only
   - What's unclear: Whether to reuse existing service account or require new scope
   - Recommendation: Add `https://www.googleapis.com/auth/spreadsheets.readonly` scope to service account

3. **Summary Length Scaling**
   - What we know: User wants proportional length (short docs -> short summary)
   - What's unclear: Exact thresholds and max_tokens mapping
   - Recommendation: Start with simple heuristic (100/300/500 tokens), tune based on results

## Sources

### Primary (HIGH confidence)
- [Docling GitHub](https://github.com/docling-project/docling) - v2.71.0, features, installation
- [Docling PyPI](https://pypi.org/project/docling/) - Version 2.71.0, Python 3.10+ requirement
- [Docling Document Converter Reference](https://docling-project.github.io/docling/reference/document_converter/) - API patterns
- [Google Drive Export API](https://developers.google.com/workspace/drive/api/reference/rest/v3/files/export) - 10MB limit, MIME types
- [Google Drive Export MIME Types](https://developers.google.com/workspace/drive/api/guides/ref-export-formats) - Format mapping table
- [LiteLLM GitHub](https://github.com/BerriAI/litellm) - Provider support, async patterns
- [LiteLLM PyPI](https://pypi.org/project/litellm/) - v1.81.6, Python 3.9+ requirement
- [gspread Documentation](https://docs.gspread.org/en/latest/) - Worksheet listing, multi-tab access
- [tenacity Documentation](https://tenacity.readthedocs.io/) - Retry patterns already used in project

### Secondary (MEDIUM confidence)
- [Docling Quickstart](https://docling-project.github.io/docling/getting_started/quickstart/) - Usage examples
- [LiteLLM Getting Started](https://docs.litellm.ai/docs/) - Basic patterns
- [gspread GitHub](https://github.com/burnash/gspread) - Worksheets() method

### Tertiary (LOW confidence)
- [Docling timeout issues](https://github.com/open-webui/open-webui/discussions/17247) - Large file handling patterns (community reports)
- [PDF extraction comparisons](https://unstract.com/blog/evaluating-python-pdf-to-text-libraries/) - Library benchmarks (blog, 2026)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - Official docs confirm all library capabilities
- Architecture: HIGH - Based on official API documentation and project patterns
- Pitfalls: MEDIUM - Mix of official docs and community reports
- Google Sheets multi-tab: HIGH - Confirmed gspread API supports worksheets() method

**Research date:** 2026-02-02
**Valid until:** 2026-03-02 (30 days - libraries are stable, Docling updates frequently)
