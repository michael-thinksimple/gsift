"""Binary file extraction via Docling.

Supports PDF, DOCX, XLSX, CSV, PPTX, HTML, Markdown, and plain text files.
Docling's markdown export preserves document structure and includes alt-text
from embedded images when available in the source document.

Vision fallback: When extracted content is below a threshold and the document
contains images, the first image is described via Claude CLI to provide
searchable content for scanned documents and image-heavy PDFs.
"""

import base64
import logging
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from googleapiclient.http import MediaIoBaseDownload

from gsift.extraction.base import ExtractionResult

logger = logging.getLogger(__name__)

# Vision fallback constants
VISION_THRESHOLD = 150  # chars - trigger vision if content below this
VISION_TIMEOUT = 180  # seconds - timeout for Claude CLI call

# MIME types this extractor handles
PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
CSV_MIME = "text/csv"
HTML_MIME = "text/html"
MARKDOWN_MIME = "text/markdown"
PLAIN_TEXT_MIME = "text/plain"

# Map MIME types to Docling input formats
# Note: Plain text not supported by Docling - handle separately
MIME_TO_FORMAT = {
    PDF_MIME: InputFormat.PDF,
    DOCX_MIME: InputFormat.DOCX,
    XLSX_MIME: InputFormat.XLSX,
    PPTX_MIME: InputFormat.PPTX,
    CSV_MIME: InputFormat.CSV,
    HTML_MIME: InputFormat.HTML,
    MARKDOWN_MIME: InputFormat.MD,
}

# Map MIME types to file extensions for temp files
MIME_TO_EXTENSION = {
    PDF_MIME: ".pdf",
    DOCX_MIME: ".docx",
    XLSX_MIME: ".xlsx",
    PPTX_MIME: ".pptx",
    CSV_MIME: ".csv",
    HTML_MIME: ".html",
    MARKDOWN_MIME: ".md",
    PLAIN_TEXT_MIME: ".txt",
}


class BinaryExtractor:
    """Extract content from binary files via Docling.

    Supported formats: PDF, DOCX, XLSX, PPTX, CSV, HTML, Markdown, plain text.

    Alt-text handling:
    - Docling's markdown export includes alt-text from embedded images when
      available in the source document. For PDFs, this depends on whether
      the PDF was created with proper accessibility tagging. For DOCX files,
      alt-text set on images in Word is preserved in the markdown output.
    """

    def __init__(self, drive_service, enable_ocr: bool = True, max_pages: int = 100):
        """
        Args:
            drive_service: DriveService instance for downloading files
            enable_ocr: Enable OCR for scanned PDFs (requires docling[easyocr])
            max_pages: Maximum pages to process for large PDFs
        """
        self._drive = drive_service.service
        self._enable_ocr = enable_ocr
        self._max_pages = max_pages
        self._converter = self._create_converter()

    def _create_converter(self) -> DocumentConverter:
        """Create Docling converter with configured options."""
        pipeline_options = PdfPipelineOptions(
            do_ocr=self._enable_ocr,
            generate_picture_images=True,  # Enable for vision fallback
        )

        return DocumentConverter(
            allowed_formats=list(MIME_TO_FORMAT.values()),
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
            },
        )

    def can_extract(self, mime_type: str) -> bool:
        """Check if this extractor handles the MIME type."""
        return mime_type in MIME_TO_FORMAT or mime_type == PLAIN_TEXT_MIME

    def extract(self, file_id: str, mime_type: str) -> ExtractionResult:
        """Extract content from a supported binary file.

        Uses Docling's markdown export which preserves:
        - Document structure (headings, lists, tables)
        - Alt-text from images when available in source
        - Table formatting as markdown tables
        """
        try:
            # Download file to temp location
            content_bytes = self._download_file(file_id)

            # Handle plain text directly (not supported by Docling)
            if mime_type == PLAIN_TEXT_MIME:
                try:
                    content = content_bytes.decode("utf-8")
                except UnicodeDecodeError:
                    content = content_bytes.decode("latin-1")
                return ExtractionResult(
                    file_id=file_id,
                    content=content,
                    success=True,
                    mime_type=mime_type,
                )

            # Check for password-protected PDF
            if mime_type == PDF_MIME and self._is_password_protected(content_bytes):
                return ExtractionResult(
                    file_id=file_id,
                    content="",
                    success=False,
                    error="extraction_failed: password protected",
                    mime_type=mime_type,
                )

            # Write to temp file for Docling
            suffix = MIME_TO_EXTENSION.get(mime_type, ".bin")
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                tmp.write(content_bytes)
                tmp_path = Path(tmp.name)

            try:
                # Convert with Docling - markdown export includes alt-text
                result = self._converter.convert(tmp_path)
                markdown_content = result.document.export_to_markdown()

                # Vision fallback: if content is sparse and images exist,
                # describe the first image via Claude CLI
                if (
                    len(markdown_content.strip()) < VISION_THRESHOLD
                    and result.document.pictures
                ):
                    description = self._describe_first_image(result)
                    if description:
                        markdown_content += f"\n\n[Image description]\n\n{description}"

                return ExtractionResult(
                    file_id=file_id,
                    content=markdown_content,
                    success=True,
                    mime_type=mime_type,
                )
            finally:
                # Clean up temp file
                tmp_path.unlink(missing_ok=True)

        except Exception as e:
            return ExtractionResult(
                file_id=file_id,
                content="",
                success=False,
                error=str(e),
                mime_type=mime_type,
            )

    def _download_file(self, file_id: str) -> bytes:
        """Download file content from Drive."""
        request = self._drive.files().get_media(fileId=file_id)

        fh = BytesIO()
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        return fh.getvalue()

    def _is_password_protected(self, content: bytes) -> bool:
        """Check if PDF is password protected."""
        # Simple heuristic: check for /Encrypt in PDF header
        # More robust: use PyPDF2 or similar
        return b"/Encrypt" in content[:4096]

    def _describe_first_image(self, result) -> str:
        """Extract and describe first image via Claude CLI.

        Args:
            result: Docling ConversionResult with pictures

        Returns:
            Image description text, or empty string on failure
        """
        try:
            picture = result.document.pictures[0]
            if not picture.image or not picture.image.uri:
                logger.debug("First picture has no image data")
                return ""

            # Extract image bytes from data URI
            image_bytes = self._get_image_bytes_from_uri(str(picture.image.uri))
            if not image_bytes:
                return ""

            # Save to temp file and describe
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                tmp.write(image_bytes)
                tmp_path = Path(tmp.name)

            try:
                return self._call_claude_vision(str(tmp_path))
            finally:
                tmp_path.unlink(missing_ok=True)

        except Exception as e:
            logger.warning(f"Vision fallback failed: {e}")
            return ""

    def _get_image_bytes_from_uri(self, uri: str) -> bytes:
        """Extract image bytes from a data URI.

        Args:
            uri: Data URI like "data:image/png;base64,<base64_data>"

        Returns:
            Decoded image bytes, or empty bytes on failure
        """
        if not uri.startswith("data:"):
            logger.debug(f"Unexpected URI format: {uri[:50]}")
            return b""

        try:
            # Parse data URI: data:<mimetype>;base64,<data>
            header, data = uri.split(",", 1)
            return base64.b64decode(data)
        except Exception as e:
            logger.warning(f"Failed to decode image URI: {e}")
            return b""

    def _call_claude_vision(self, image_path: str) -> str:
        """Call Claude CLI to describe an image.

        Args:
            image_path: Path to image file

        Returns:
            Description text, or error message on failure
        """
        prompt = (
            "Describe this document image for search indexing. "
            "Include any visible text, the type of document, and key details."
        )

        try:
            result = subprocess.run(
                ["claude", "-p", f"{prompt} @{image_path}"],
                capture_output=True,
                text=True,
                timeout=VISION_TIMEOUT,
            )

            if result.returncode != 0:
                logger.warning(f"Claude CLI failed: {result.stderr}")
                return ""

            return result.stdout.strip()

        except subprocess.TimeoutExpired:
            logger.warning(f"Claude CLI timed out after {VISION_TIMEOUT}s")
            return ""
        except FileNotFoundError:
            logger.warning("Claude CLI not found - is it installed?")
            return ""
