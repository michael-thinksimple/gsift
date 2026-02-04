# Vision Fallback for Binary Extraction

**Date:** 2026-02-04

## Problem

When Docling extracts content from PDFs/DOCX files, embedded images are processed with OCR. If OCR finds no text (logos, photos, scanned documents with poor quality), those images contribute nothing to the extracted content.

For documents that are primarily images (scanned docs, image-only PDFs), this results in empty or near-empty content, making them unsearchable.

## Solution

Add a vision fallback: when extracted content is below a threshold, use Claude CLI to describe the first image in the document.

## Design

### Trigger Logic

After Docling extraction, if `len(content.strip()) < 150` and document contains images, trigger vision fallback.

### What Gets Described

First image only. Keeps API costs low while capturing the essence of single-page scans or image-heavy docs.

### Implementation

**File:** `src/gsift/extraction/binary.py`

```python
VISION_THRESHOLD = 150  # chars
VISION_TIMEOUT = 180    # seconds

# In extract() method, after getting markdown:
if len(markdown_content.strip()) < VISION_THRESHOLD and result.document.pictures:
    description = self._describe_first_image(result)
    markdown_content += f"\n\n[Image description]\n\n{description}"
```

**New methods:**

1. `_describe_first_image(result)` - Extract first image from Docling result, save to temp file, call Claude CLI
2. `_call_claude_vision(image_path)` - Subprocess call to `claude -p "prompt @image_path"`

### Claude CLI Call

```python
def _call_claude_vision(self, image_path: str) -> str:
    prompt = "Describe this document image for search indexing. Include any visible text, the type of document, and key details."

    result = subprocess.run(
        ["claude", "-p", f"{prompt} @{image_path}"],
        capture_output=True,
        text=True,
        timeout=180,
    )

    if result.returncode != 0:
        return f"[Vision description failed: {result.stderr}]"

    return result.stdout.strip()
```

### Constants

| Constant | Value | Rationale |
|----------|-------|-----------|
| `VISION_THRESHOLD` | 150 chars | Catches empty/near-empty extractions without over-triggering |
| `VISION_TIMEOUT` | 180 seconds | Claude vision can be slow |

### No Config Changes

- Uses existing Claude CLI authentication
- Threshold is hardcoded (can be made configurable later if needed)

## Trade-offs

- **First image only:** May miss content in multi-image docs, but keeps costs low
- **Hardcoded threshold:** Simple but not tunable per-user
- **Claude CLI dependency:** Requires Claude Code to be installed and authenticated
