"""Google Workspace file extraction via Drive Export API, Slides API, and Sheets API."""

from typing import Optional, Union

import gspread
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials as OAuthCredentials
from googleapiclient.discovery import build

from gsift.extraction.base import ExtractionResult

# MIME types this extractor handles
GOOGLE_DOCS_MIME = "application/vnd.google-apps.document"
GOOGLE_SLIDES_MIME = "application/vnd.google-apps.presentation"
GOOGLE_SHEETS_MIME = "application/vnd.google-apps.spreadsheet"

# Export formats
TEXT_PLAIN = "text/plain"
CSV = "text/csv"


class WorkspaceExtractor:
    """Extract content from Google Workspace files.

    Extraction details:
    - Docs: Export as text/plain via Drive API. Alt-text from embedded images
      is included inline by the Drive Export API.
    - Slides: Fetch individual slides via Slides API, concatenate with
      "Slide N:" markers to preserve slide boundaries per user requirement.
    - Sheets: Export all tabs via Sheets API (gspread), each tab as markdown
      section with H2 header (## Tab Name) per user requirement "tab names as headers".
    """

    def __init__(
        self,
        drive_service,
        service_account_path: Optional[str] = None,
        oauth_credentials: Optional[OAuthCredentials] = None,
    ):
        """
        Args:
            drive_service: DriveService instance for Drive API calls
            service_account_path: Path to service account JSON for Sheets/Slides API
            oauth_credentials: OAuth credentials (alternative to service account)
        """
        self._drive = drive_service.service
        self._sa_path = service_account_path
        self._oauth_creds = oauth_credentials

    def can_extract(self, mime_type: str) -> bool:
        """Check if this extractor handles the MIME type."""
        return mime_type in (GOOGLE_DOCS_MIME, GOOGLE_SLIDES_MIME, GOOGLE_SHEETS_MIME)

    def extract(self, file_id: str, mime_type: str) -> ExtractionResult:
        """Extract content from a Google Workspace file."""
        try:
            if mime_type == GOOGLE_SHEETS_MIME:
                content = self._extract_sheets(file_id)
            elif mime_type == GOOGLE_SLIDES_MIME:
                content = self._extract_slides(file_id)
            else:
                # Docs export as plain text (includes alt-text from images)
                content = self._export_as_text(file_id)

            return ExtractionResult(
                file_id=file_id,
                content=content,
                success=True,
                mime_type=mime_type,
            )
        except Exception as e:
            return ExtractionResult(
                file_id=file_id,
                content="",
                success=False,
                error=str(e),
                mime_type=mime_type,
            )

    def _export_as_text(self, file_id: str) -> str:
        """Export a Google Doc as plain text via Drive API.

        Note: Drive Export API's text/plain format preserves alt-text from
        embedded images inline in the exported text.
        """
        response = self._drive.files().export(
            fileId=file_id,
            mimeType=TEXT_PLAIN,
        ).execute()
        # Response is bytes for export
        if isinstance(response, bytes):
            return response.decode("utf-8")
        return response

    def _extract_slides(self, file_id: str) -> str:
        """Extract content from Google Slides with slide boundary markers.

        Uses Slides API to fetch individual slides and concatenates with
        "Slide N:" markers to preserve slide boundaries per user requirement.
        """
        # Create Slides API service with available credentials
        if self._sa_path:
            scopes = [
                "https://www.googleapis.com/auth/presentations.readonly",
                "https://www.googleapis.com/auth/drive.readonly",
            ]
            creds = service_account.Credentials.from_service_account_file(
                self._sa_path, scopes=scopes
            )
        elif self._oauth_creds:
            creds = self._oauth_creds
        else:
            raise ValueError("No credentials available for Slides API")
        slides_service = build("slides", "v1", credentials=creds)

        # Get presentation with all slides
        presentation = slides_service.presentations().get(
            presentationId=file_id
        ).execute()

        slides = presentation.get("slides", [])
        parts = []

        for i, slide in enumerate(slides, start=1):
            parts.append(f"Slide {i}:")

            # Extract text from all page elements
            slide_text = self._extract_slide_text(slide)
            if slide_text:
                parts.append(slide_text)
            parts.append("")  # Blank line between slides

        return "\n".join(parts)

    def _extract_slide_text(self, slide: dict) -> str:
        """Extract all text content from a slide's page elements."""
        texts = []

        for element in slide.get("pageElements", []):
            # Handle shapes with text
            if "shape" in element:
                shape = element["shape"]
                if "text" in shape:
                    text = self._extract_text_content(shape["text"])
                    if text:
                        texts.append(text)

            # Handle tables
            if "table" in element:
                table = element["table"]
                for row in table.get("tableRows", []):
                    row_texts = []
                    for cell in row.get("tableCells", []):
                        if "text" in cell:
                            cell_text = self._extract_text_content(cell["text"])
                            if cell_text:
                                row_texts.append(cell_text)
                    if row_texts:
                        texts.append(" | ".join(row_texts))

            # Handle speaker notes (in notesPage)
            # Alt-text from images is in element.get("description", "")
            if element.get("description"):
                texts.append(f"[Image: {element['description']}]")

        return "\n".join(texts)

    def _extract_text_content(self, text_content: dict) -> str:
        """Extract plain text from Slides text content structure."""
        texts = []
        for element in text_content.get("textElements", []):
            if "textRun" in element:
                content = element["textRun"].get("content", "")
                # Strip trailing newlines but preserve internal structure
                if content and content.strip():
                    texts.append(content.rstrip("\n"))
        return " ".join(texts)

    def _extract_sheets(self, file_id: str) -> str:
        """Extract all sheets from a Google Spreadsheet via Sheets API.

        Each tab is formatted as a markdown section with H2 header (## Tab Name)
        followed by the tab content as a markdown table. This implements the
        user requirement "tab names as headers" using markdown section headers.
        """
        # Use gspread with available credentials for Sheets API access
        if self._sa_path:
            scopes = [
                "https://www.googleapis.com/auth/spreadsheets.readonly",
                "https://www.googleapis.com/auth/drive.readonly",
            ]
            creds = service_account.Credentials.from_service_account_file(
                self._sa_path, scopes=scopes
            )
        elif self._oauth_creds:
            creds = self._oauth_creds
        else:
            raise ValueError("No credentials available for Sheets API")
        gc = gspread.authorize(creds)

        spreadsheet = gc.open_by_key(file_id)
        worksheets = spreadsheet.worksheets()

        # Combine all sheets with markdown H2 headers for tab names
        parts = []
        for ws in worksheets:
            parts.append(f"## {ws.title}")  # Tab name as markdown H2 header
            rows = ws.get_all_values()
            if rows:
                # Format as markdown table
                # First row as header
                if len(rows) > 0:
                    parts.append("| " + " | ".join(str(cell) for cell in rows[0]) + " |")
                    parts.append("| " + " | ".join("---" for _ in rows[0]) + " |")
                # Remaining rows as data
                for row in rows[1:]:
                    parts.append("| " + " | ".join(str(cell) for cell in row) + " |")
            parts.append("")  # Blank line between sheets

        return "\n".join(parts)
