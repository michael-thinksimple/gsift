"""Google Drive API service wrapper.

Provides authenticated access to Drive API using service account credentials.
"""

from pathlib import Path
from typing import Any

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


def create_drive_service(service_account_path: str | Path) -> DriveService:
    """Factory function to create a Drive service.

    Args:
        service_account_path: Path to service account JSON key file.

    Returns:
        Authenticated DriveService instance.
    """
    return DriveService(service_account_path)
