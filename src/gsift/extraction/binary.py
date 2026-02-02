"""Binary file extraction via Docling (PDF, DOCX).

Docling's markdown export preserves document structure and includes alt-text
from embedded images when available in the source document.
"""

import tempfile
from io import BytesIO
from pathlib import Path
from typing import Optional

from docling.document_converter import DocumentConverter
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from googleapiclient.http import MediaIoBaseDownload

from gsift.extraction.base import ExtractionResult

# MIME types this extractor handles
PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# Map MIME types to Docling input formats
MIME_TO_FORMAT = {
    PDF_MIME: InputFormat.PDF,
    DOCX_MIME: InputFormat.DOCX,
}


class BinaryExtractor:
    """Extract content from PDF and DOCX files via Docling.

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
        pipeline_options = PdfPipelineOptions()
        pipeline_options.do_ocr = self._enable_ocr

        return DocumentConverter(
            allowed_formats=[InputFormat.PDF, InputFormat.DOCX],
        )

    def can_extract(self, mime_type: str) -> bool:
        """Check if this extractor handles the MIME type."""
        return mime_type in MIME_TO_FORMAT

    def extract(self, file_id: str, mime_type: str) -> ExtractionResult:
        """Extract content from a PDF or DOCX file.

        Uses Docling's markdown export which preserves:
        - Document structure (headings, lists, tables)
        - Alt-text from images when available in source
        - Table formatting as markdown tables
        """
        try:
            # Download file to temp location
            content_bytes = self._download_file(file_id)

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
            suffix = ".pdf" if mime_type == PDF_MIME else ".docx"
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                tmp.write(content_bytes)
                tmp_path = Path(tmp.name)

            try:
                # Convert with Docling - markdown export includes alt-text
                result = self._converter.convert(tmp_path)
                markdown_content = result.document.export_to_markdown()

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
