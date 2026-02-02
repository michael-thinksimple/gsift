"""Checkpoint state management for crawl resume capability.

Provides durable storage of crawl progress in SQLite, enabling
interrupted crawls to resume from their last checkpoint.
"""

from datetime import datetime
from pathlib import Path
from typing import Optional
import uuid

from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session

from gsift.storage.models import Base, CrawlCheckpoint


class CheckpointStore:
    """Manages crawl checkpoint state in SQLite.

    Tracks which folders have been processed, enabling resume
    after interruption.
    """

    def __init__(self, db_path: Path, crawl_id: Optional[str] = None) -> None:
        """Initialize checkpoint store.

        Args:
            db_path: Path to SQLite database file.
            crawl_id: Existing crawl ID to resume, or None to start new crawl.
        """
        self.db_path = db_path
        self.engine = create_engine(
            f"sqlite:///{db_path}",
            echo=False,
            connect_args={"check_same_thread": False},
        )
        # Ensure tables exist
        db_path.parent.mkdir(parents=True, exist_ok=True)
        Base.metadata.create_all(self.engine)

        # Get or create crawl ID
        self.crawl_id = crawl_id or str(uuid.uuid4())

    def get_latest_crawl_id(self) -> Optional[str]:
        """Get the most recent incomplete crawl ID for resume.

        Returns:
            Crawl ID if an incomplete crawl exists, None otherwise.
        """
        with Session(self.engine) as session:
            stmt = (
                select(CrawlCheckpoint.crawl_id)
                .where(CrawlCheckpoint.state.in_(["pending", "in_progress"]))
                .order_by(CrawlCheckpoint.started_at.desc())
                .limit(1)
            )
            result = session.scalar(stmt)
            return result

    def add_folder(
        self,
        folder_id: str,
        folder_path: str = "/",
        depth: int = 0,
    ) -> None:
        """Add a folder to the crawl queue.

        Args:
            folder_id: Google Drive folder ID.
            folder_path: Human-readable path for logging.
            depth: Depth in folder hierarchy.
        """
        with Session(self.engine) as session:
            checkpoint = CrawlCheckpoint(
                crawl_id=self.crawl_id,
                folder_id=folder_id,
                state="pending",
                folder_path=folder_path,
                depth=depth,
            )
            session.merge(checkpoint)
            session.commit()

    def get_pending_folders(self) -> list[tuple[str, str, int]]:
        """Get folders waiting to be processed.

        Returns:
            List of (folder_id, folder_path, depth) tuples for pending folders.
        """
        with Session(self.engine) as session:
            stmt = (
                select(
                    CrawlCheckpoint.folder_id,
                    CrawlCheckpoint.folder_path,
                    CrawlCheckpoint.depth,
                )
                .where(CrawlCheckpoint.crawl_id == self.crawl_id)
                .where(CrawlCheckpoint.state == "pending")
                .order_by(CrawlCheckpoint.depth)  # BFS: process shallower first
            )
            results = session.execute(stmt).all()
            return [(r[0], r[1], r[2]) for r in results]

    def mark_in_progress(
        self,
        folder_id: str,
        page_token: Optional[str] = None,
    ) -> None:
        """Mark folder as currently being processed.

        Args:
            folder_id: Google Drive folder ID.
            page_token: Pagination token if resuming mid-folder.
        """
        with Session(self.engine) as session:
            stmt = (
                update(CrawlCheckpoint)
                .where(CrawlCheckpoint.crawl_id == self.crawl_id)
                .where(CrawlCheckpoint.folder_id == folder_id)
                .values(
                    state="in_progress",
                    started_at=datetime.utcnow(),
                    page_token=page_token,
                )
            )
            session.execute(stmt)
            session.commit()

    def update_progress(
        self,
        folder_id: str,
        files_processed: int,
        page_token: Optional[str] = None,
    ) -> None:
        """Update progress within a folder (for mid-crawl checkpointing).

        Args:
            folder_id: Google Drive folder ID.
            files_processed: Number of files processed so far.
            page_token: Next page token if more pages remain.
        """
        with Session(self.engine) as session:
            stmt = (
                update(CrawlCheckpoint)
                .where(CrawlCheckpoint.crawl_id == self.crawl_id)
                .where(CrawlCheckpoint.folder_id == folder_id)
                .values(
                    files_processed=files_processed,
                    page_token=page_token,
                )
            )
            session.execute(stmt)
            session.commit()

    def mark_completed(self, folder_id: str, files_processed: int) -> None:
        """Mark folder as successfully processed.

        Args:
            folder_id: Google Drive folder ID.
            files_processed: Total files processed in folder.
        """
        with Session(self.engine) as session:
            stmt = (
                update(CrawlCheckpoint)
                .where(CrawlCheckpoint.crawl_id == self.crawl_id)
                .where(CrawlCheckpoint.folder_id == folder_id)
                .values(
                    state="completed",
                    completed_at=datetime.utcnow(),
                    files_processed=files_processed,
                    page_token=None,
                )
            )
            session.execute(stmt)
            session.commit()

    def mark_failed(self, folder_id: str, error_message: str) -> None:
        """Mark folder as failed with error message.

        Args:
            folder_id: Google Drive folder ID.
            error_message: Description of the failure.
        """
        with Session(self.engine) as session:
            stmt = (
                update(CrawlCheckpoint)
                .where(CrawlCheckpoint.crawl_id == self.crawl_id)
                .where(CrawlCheckpoint.folder_id == folder_id)
                .values(
                    state="failed",
                    error_message=error_message,
                    completed_at=datetime.utcnow(),
                )
            )
            session.execute(stmt)
            session.commit()

    def is_completed(self, folder_id: str) -> bool:
        """Check if folder has already been completed.

        Args:
            folder_id: Google Drive folder ID.

        Returns:
            True if folder is marked completed for this crawl.
        """
        with Session(self.engine) as session:
            stmt = (
                select(CrawlCheckpoint.state)
                .where(CrawlCheckpoint.crawl_id == self.crawl_id)
                .where(CrawlCheckpoint.folder_id == folder_id)
            )
            state = session.scalar(stmt)
            return state == "completed"

    def get_stats(self) -> dict:
        """Get crawl statistics.

        Returns:
            Dictionary with counts by state.
        """
        with Session(self.engine) as session:
            states = ["pending", "in_progress", "completed", "failed"]
            stats = {}
            for state in states:
                stmt = (
                    select(CrawlCheckpoint)
                    .where(CrawlCheckpoint.crawl_id == self.crawl_id)
                    .where(CrawlCheckpoint.state == state)
                )
                count = len(session.scalars(stmt).all())
                stats[state] = count
            return stats
