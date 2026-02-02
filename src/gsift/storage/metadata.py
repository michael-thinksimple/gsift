"""SQLite metadata store implementation.

This module provides the SQLite implementation of the MetadataStore protocol
using SQLAlchemy 2.0 ORM patterns.
"""

from pathlib import Path
from typing import List, Optional

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from gsift.storage.models import Base, File, ProcessingStatus


class SQLiteMetadataStore:
    """SQLite implementation of metadata storage.

    Uses SQLAlchemy 2.0 with a local SQLite database for storing file metadata,
    permissions, and processing status.

    This class implements the MetadataStore protocol.
    """

    def __init__(self, db_path: Path) -> None:
        """Initialize the SQLite metadata store.

        Args:
            db_path: Path to the SQLite database file.
        """
        self.db_path = db_path
        self.engine = create_engine(
            f"sqlite:///{db_path}",
            echo=False,
            connect_args={"check_same_thread": False},  # Required for SQLite
        )

    def initialize(self) -> None:
        """Create tables if not exists.

        This method is idempotent - safe to call multiple times.
        Creates the parent directory if needed.
        """
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        Base.metadata.create_all(self.engine)

    def get_file(self, file_id: str) -> Optional[dict]:
        """Retrieve file metadata by Google Drive file ID.

        Args:
            file_id: The Google Drive file ID (44-character string).

        Returns:
            Dictionary containing file metadata if found, None otherwise.
        """
        with Session(self.engine) as session:
            stmt = select(File).where(File.file_id == file_id)
            result = session.scalars(stmt).first()
            if result:
                return {
                    "file_id": result.file_id,
                    "name": result.name,
                    "mime_type": result.mime_type,
                    "path": result.path,
                    "parent_id": result.parent_id,
                    "size_bytes": result.size_bytes,
                    "created_time": result.created_time,
                    "modified_time": result.modified_time,
                    "md5_checksum": result.md5_checksum,
                    "web_view_link": result.web_view_link,
                    "indexed_at": result.indexed_at,
                }
            return None

    def upsert_file(self, file_id: str, metadata: dict) -> None:
        """Insert or update file metadata.

        Uses SQLAlchemy's merge pattern for upsert behavior.

        Args:
            file_id: The Google Drive file ID.
            metadata: Dictionary of file metadata fields to store.
        """
        with Session(self.engine) as session:
            # Create File object with provided metadata
            file_data = {"file_id": file_id, **metadata}
            file_obj = File(**file_data)
            session.merge(file_obj)
            session.commit()

    def list_pending(self, limit: int = 100) -> List[dict]:
        """Get files pending processing (embedding generation).

        Args:
            limit: Maximum number of files to return.

        Returns:
            List of file metadata dictionaries for files that need processing.
        """
        with Session(self.engine) as session:
            stmt = (
                select(File)
                .join(ProcessingStatus)
                .where(ProcessingStatus.status == "pending")
                .limit(limit)
            )
            results = session.scalars(stmt).all()
            return [{"file_id": f.file_id, "name": f.name} for f in results]

    def delete_file(self, file_id: str) -> None:
        """Remove file metadata by ID.

        Deletion cascades to related permissions and processing status.

        Args:
            file_id: The Google Drive file ID to delete.
        """
        with Session(self.engine) as session:
            stmt = select(File).where(File.file_id == file_id)
            file_obj = session.scalars(stmt).first()
            if file_obj:
                session.delete(file_obj)
                session.commit()

    def close(self) -> None:
        """Clean up resources (dispose of engine).

        Should be called when the store is no longer needed.
        """
        self.engine.dispose()
