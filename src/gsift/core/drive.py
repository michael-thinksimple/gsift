"""Google Drive API service wrapper.

Provides authenticated access to Drive API using service account credentials.
"""

from pathlib import Path
from typing import Any, Iterator, Optional

from google.oauth2 import service_account
from googleapiclient.discovery import build, Resource

# Drive API read-only scope for indexing
SCOPES = ['https://www.googleapis.com/auth/drive.readonly']


class DriveService:
    """Wrapper for Google Drive API v3 service.

    Provides an authenticated Drive API client using service account credentials.
    """

    def __init__(self, service_account_path: str | Path) -> None:
        """Initialize Drive service with service account credentials.

        Args:
            service_account_path: Path to service account JSON key file.

        Raises:
            FileNotFoundError: If service account file doesn't exist.
            ValueError: If credentials are invalid.
        """
        sa_path = Path(service_account_path)
        if not sa_path.exists():
            raise FileNotFoundError(f"Service account file not found: {sa_path}")

        try:
            self._credentials = service_account.Credentials.from_service_account_file(
                str(sa_path),
                scopes=SCOPES
            )
        except Exception as e:
            raise ValueError(f"Invalid service account credentials: {e}") from e

        self._service: Resource = build('drive', 'v3', credentials=self._credentials)

    @property
    def service(self) -> Resource:
        """Get the underlying Drive API service object."""
        return self._service

    @property
    def service_account_email(self) -> str:
        """Get the service account email for sharing verification."""
        return self._credentials.service_account_email

    def get_start_page_token(self, drive_id: Optional[str] = None) -> str:
        """Get starting page token for tracking future changes.

        Call after a full index completes to get the token for future incremental syncs.

        Args:
            drive_id: Optional shared drive ID for scoped tokens.

        Returns:
            Page token string (doesn't expire but can be invalidated).
        """
        params = {"supportsAllDrives": True}
        if drive_id:
            params["driveId"] = drive_id

        response = self._service.changes().getStartPageToken(**params).execute()
        return response.get("startPageToken")

    def list_changes(
        self,
        page_token: str,
        page_size: int = 100,
    ) -> Iterator[tuple[list[dict], Optional[str]]]:
        """Iterate through all changes since the given token.

        Args:
            page_token: Token from previous sync or getStartPageToken.
            page_size: Number of changes per page (default 100, max 1000).

        Yields:
            Tuple of (changes list, new_start_page_token or None).
            The final yield includes the new start token for next sync.

        Raises:
            HttpError: On API errors (410 means token invalidated).
        """
        # Define fields to request (from RESEARCH.md)
        CHANGE_FIELDS = (
            "nextPageToken,newStartPageToken,"
            "changes(fileId,removed,time,changeType,"
            "file(id,name,mimeType,parents,size,createdTime,modifiedTime,"
            "webViewLink,md5Checksum,driveId,trashed,"
            "permissions(id,type,role,emailAddress,domain,displayName,"
            "expirationTime,deleted,"
            "permissionDetails(permissionType,role,inherited,inheritedFrom))))"
        )

        while page_token:
            response = self._service.changes().list(
                pageToken=page_token,
                includeRemoved=True,
                includeItemsFromAllDrives=True,
                supportsAllDrives=True,
                fields=CHANGE_FIELDS,
                pageSize=min(page_size, 1000),
            ).execute()

            changes = response.get("changes", [])
            new_start_token = response.get("newStartPageToken")

            yield changes, new_start_token

            page_token = response.get("nextPageToken")


def create_drive_service(service_account_path: str | Path) -> DriveService:
    """Factory function to create a Drive service.

    Args:
        service_account_path: Path to service account JSON key file.

    Returns:
        Authenticated DriveService instance.
    """
    return DriveService(service_account_path)
