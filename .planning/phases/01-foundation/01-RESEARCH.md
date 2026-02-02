# Phase 1: Foundation - Research

**Researched:** 2026-02-02
**Domain:** Python package scaffolding, storage interfaces, CLI foundation
**Confidence:** HIGH

## Summary

This research covers the technical foundations for gsift Phase 1: establishing a Python package with src layout, defining abstract storage interfaces, implementing SQLite and ChromaDB storage backends, and creating a CLI entry point with proper exit codes.

The standard approach uses:
- **src layout** with pyproject.toml for package structure (prevents import issues, ensures tests run against installed package)
- **Protocol or ABC** for storage interfaces (Protocol preferred for structural typing, ABC acceptable for enforcement)
- **SQLAlchemy 2.0** with DeclarativeBase for metadata storage (type-safe, modern patterns)
- **ChromaDB PersistentClient** for vector storage (local SQLite + HNSW files)
- **Typer** for CLI with `typer.Exit(code=N)` for exit codes
- **platformdirs** for XDG-compliant directory paths
- **PyYAML + Pydantic** for configuration parsing and validation

**Primary recommendation:** Use src layout, Protocol-based interfaces, SQLAlchemy 2.0 DeclarativeBase patterns, and platformdirs for XDG paths. Keep CLI thin - all logic in library layer.

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python | >=3.10 | Runtime | Required by sentence-transformers and other dependencies |
| SQLAlchemy | 2.0.46 | ORM for SQLite | Modern type-safe ORM with DeclarativeBase, Mapped annotations |
| ChromaDB | 1.4.1 | Vector database | Embedded vector DB, PersistentClient stores to disk, zero setup |
| Typer | 0.21.1 | CLI framework | Type-hint based CLI, automatic help, shell completion |
| platformdirs | 4.5.1 | XDG directories | Cross-platform user directory resolution, follows XDG spec |
| PyYAML | latest | YAML parsing | Standard YAML library, yaml.safe_load() |
| Pydantic | 2.12.5 | Config validation | Type-safe validation for configuration models |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| Rich | 14.3.2 | CLI formatting | Human-readable output, progress bars (typer[all] includes) |
| setuptools | >=69 | Build backend | Required for pyproject.toml build |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Protocol | ABC (abc.ABC) | ABC enforces at runtime; Protocol is structural typing (more Pythonic) |
| platformdirs | xdg-base-dirs | xdg-base-dirs is Linux-only; platformdirs works cross-platform |
| PyYAML | ruamel.yaml | ruamel.yaml preserves comments but adds complexity |
| Pydantic | dataclasses | Pydantic provides validation; dataclasses are simpler but no validation |

**Installation:**
```bash
pip install \
    sqlalchemy==2.0.46 \
    chromadb==1.4.1 \
    typer[all]==0.21.1 \
    platformdirs==4.5.1 \
    pyyaml \
    pydantic==2.12.5
```

## Architecture Patterns

### Recommended Project Structure

```
gsift/
├── src/
│   └── gsift/
│       ├── __init__.py          # Package version, exports
│       ├── __main__.py          # python -m gsift entry
│       ├── cli/                  # CLI layer (thin wrapper)
│       │   ├── __init__.py
│       │   └── main.py          # Typer app, command routing
│       ├── core/                 # Business logic
│       │   ├── __init__.py
│       │   └── config.py        # Configuration loading
│       └── storage/              # Storage layer
│           ├── __init__.py
│           ├── interfaces.py    # Abstract interfaces (Protocol)
│           ├── metadata.py      # SQLite implementation
│           ├── vectors.py       # ChromaDB implementation
│           └── models.py        # SQLAlchemy models
├── tests/
│   ├── __init__.py
│   ├── test_storage.py
│   └── test_cli.py
├── pyproject.toml
└── README.md
```

### Pattern 1: Protocol-Based Storage Interfaces

**What:** Define storage contracts using typing.Protocol for structural subtyping.
**When to use:** When you want type checking without requiring inheritance.

```python
# Source: Python typing documentation
from typing import Protocol, Optional, List
from datetime import datetime

class MetadataStore(Protocol):
    """Protocol for metadata storage operations."""

    def initialize(self) -> None:
        """Create tables/schema if not exists."""
        ...

    def get_file(self, file_id: str) -> Optional[dict]:
        """Retrieve file metadata by ID."""
        ...

    def upsert_file(self, file_id: str, metadata: dict) -> None:
        """Insert or update file metadata."""
        ...

    def list_pending(self, limit: int = 100) -> List[dict]:
        """Get files pending processing."""
        ...

class VectorStore(Protocol):
    """Protocol for vector storage operations."""

    def initialize(self) -> None:
        """Initialize collection/index."""
        ...

    def add(self, file_id: str, embedding: List[float], metadata: dict) -> None:
        """Add embedding with metadata."""
        ...

    def query(self, embedding: List[float], n_results: int = 10) -> List[dict]:
        """Query similar embeddings."""
        ...

    def delete(self, file_id: str) -> None:
        """Remove embedding by file ID."""
        ...
```

### Pattern 2: SQLAlchemy 2.0 DeclarativeBase Models

**What:** Modern SQLAlchemy model definition with type annotations.
**When to use:** For all SQLAlchemy models in the project.

```python
# Source: SQLAlchemy 2.0 ORM Quick Start
from typing import Optional, List
from datetime import datetime
from sqlalchemy import String, Text, ForeignKey, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

class Base(DeclarativeBase):
    pass

class File(Base):
    __tablename__ = "files"

    file_id: Mapped[str] = mapped_column(String(44), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(127))
    path: Mapped[str] = mapped_column(Text)
    parent_id: Mapped[Optional[str]] = mapped_column(String(44))
    size_bytes: Mapped[Optional[int]]
    created_time: Mapped[Optional[datetime]]
    modified_time: Mapped[Optional[datetime]]
    md5_checksum: Mapped[Optional[str]] = mapped_column(String(32))
    drive_url: Mapped[Optional[str]] = mapped_column(Text)
    indexed_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    permissions: Mapped[List["Permission"]] = relationship(
        back_populates="file", cascade="all, delete-orphan"
    )
    status: Mapped["ProcessingStatus"] = relationship(
        back_populates="file", cascade="all, delete-orphan", uselist=False
    )

class Permission(Base):
    __tablename__ = "permissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    file_id: Mapped[str] = mapped_column(ForeignKey("files.file_id", ondelete="CASCADE"))
    permission_id: Mapped[str] = mapped_column(String(44))
    type: Mapped[str] = mapped_column(String(16))  # user, group, domain, anyone
    role: Mapped[str] = mapped_column(String(16))  # owner, writer, reader, etc.
    email_address: Mapped[Optional[str]] = mapped_column(String(255))
    domain: Mapped[Optional[str]] = mapped_column(String(255))

    file: Mapped["File"] = relationship(back_populates="permissions")

class ProcessingStatus(Base):
    __tablename__ = "processing_status"

    file_id: Mapped[str] = mapped_column(
        ForeignKey("files.file_id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(String(16), default="pending")
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(default=0)
    last_attempt: Mapped[Optional[datetime]]
    processed_at: Mapped[Optional[datetime]]

    file: Mapped["File"] = relationship(back_populates="status")
```

### Pattern 3: ChromaDB PersistentClient Setup

**What:** Initialize ChromaDB with persistent local storage.
**When to use:** For vector storage that survives process restarts.

```python
# Source: ChromaDB Cookbook - Storage Layout
import chromadb
from pathlib import Path

def create_vector_store(data_dir: Path) -> chromadb.Collection:
    """Create or open ChromaDB collection with persistent storage."""
    chroma_path = data_dir / "chroma"
    client = chromadb.PersistentClient(path=str(chroma_path))

    collection = client.get_or_create_collection(
        name="gsift_documents",
        metadata={"hnsw:space": "cosine"}  # Cosine similarity
    )
    return collection
```

### Pattern 4: XDG Directory Resolution with platformdirs

**What:** Get platform-appropriate paths for config and data.
**When to use:** Whenever accessing config or data directories.

```python
# Source: platformdirs documentation
from pathlib import Path
from platformdirs import user_config_dir, user_data_dir

APP_NAME = "gsift"

def get_config_dir() -> Path:
    """Get XDG config directory (~/.config/gsift/)."""
    return Path(user_config_dir(APP_NAME))

def get_data_dir(profile: str = "default") -> Path:
    """Get XDG data directory (~/.local/share/gsift/<profile>/)."""
    return Path(user_data_dir(APP_NAME)) / profile

def get_config_file() -> Path:
    """Get path to config.yaml."""
    return get_config_dir() / "config.yaml"
```

### Pattern 5: Typer CLI with Exit Codes

**What:** CLI entry point with proper exit codes for scripting.
**When to use:** For the main CLI application.

```python
# Source: Typer Terminating documentation
import typer
from typing import Optional

app = typer.Typer(
    name="gsift",
    help="Semantic search for Google Drive",
    add_completion=True,
    pretty_exceptions_show_locals=False,  # Don't leak sensitive data
)

@app.callback()
def main(
    profile: Optional[str] = typer.Option(None, "--profile", "-p", help="Profile name"),
    json_output: bool = typer.Option(False, "--json", help="Output as JSON"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
):
    """gsift: Semantic search for Google Drive."""
    pass

@app.command()
def version():
    """Show version information."""
    from gsift import __version__
    typer.echo(f"gsift {__version__}")
    raise typer.Exit(code=0)

def cli():
    """Entry point for CLI."""
    try:
        app()
    except Exception as e:
        # Global error handler
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=1)

if __name__ == "__main__":
    cli()
```

### Pattern 6: YAML Configuration with Pydantic Validation

**What:** Load YAML config and validate with Pydantic.
**When to use:** For configuration file handling.

```python
# Source: Pydantic + PyYAML pattern
from pathlib import Path
from typing import Optional
import yaml
from pydantic import BaseModel, Field

class ProfileConfig(BaseModel):
    """Configuration for a single profile."""
    service_account: Optional[str] = Field(None, description="Path to service account JSON")

class GsiftConfig(BaseModel):
    """Root configuration model."""
    require_profile: bool = Field(False, description="Require explicit --profile flag")
    default_profile: str = Field("default", description="Default profile name")
    profiles: dict[str, ProfileConfig] = Field(default_factory=dict)

def load_config(config_path: Path) -> GsiftConfig:
    """Load and validate configuration from YAML file."""
    if not config_path.exists():
        return GsiftConfig()

    with open(config_path) as f:
        raw = yaml.safe_load(f) or {}

    return GsiftConfig.model_validate(raw)
```

### Anti-Patterns to Avoid

- **CLI containing business logic:** CLI should only parse arguments and format output. All logic goes in `core/` or `storage/`.
- **Direct file path usage:** Always use platformdirs for user directories to ensure cross-platform compatibility.
- **Mutable default arguments:** Use `Field(default_factory=dict)` not `Field(default={})`.
- **Raw SQLite queries:** Use SQLAlchemy ORM for all database operations.
- **Hardcoded paths:** Use configuration and environment variables.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| XDG directory paths | Custom path resolution | platformdirs | Handles all platforms, XDG spec compliance |
| YAML parsing | Custom parser | PyYAML safe_load | Well-tested, secure by default |
| Config validation | Manual type checks | Pydantic | Automatic validation, clear error messages |
| CLI argument parsing | argparse boilerplate | Typer | Type hints → arguments, auto help |
| Vector storage | Custom embedding DB | ChromaDB | HNSW index, persistence, metadata filtering |
| DB migrations | Manual ALTER TABLE | SQLAlchemy + optional Alembic | Schema versioning, rollback support |

**Key insight:** Foundation phase should use mature, well-tested libraries. Don't reinvent directory resolution, CLI parsing, or storage engines - focus on wiring them together correctly.

## Common Pitfalls

### Pitfall 1: Tests Running Against Source Instead of Installed Package

**What goes wrong:** Tests import from local directory instead of installed package, hiding import/packaging issues.
**Why it happens:** Flat layout or missing editable install.
**How to avoid:** Use src layout + editable install (`pip install -e .`).
**Warning signs:** Tests pass locally but package fails after pip install.

### Pitfall 2: ChromaDB Collection Name Conflicts

**What goes wrong:** Multiple profiles or tests collide on same collection name.
**Why it happens:** Hardcoded collection name without profile isolation.
**How to avoid:** Include profile name in collection name: `gsift_documents_{profile}`.
**Warning signs:** Data from wrong profile appears in queries.

### Pitfall 3: SQLite Concurrent Access Issues

**What goes wrong:** "database is locked" errors under concurrent access.
**Why it happens:** SQLite has limited concurrent write support.
**How to avoid:** Use connection pooling with `pool_size=1` for SQLite, or use WAL mode.
**Warning signs:** Intermittent "database is locked" errors.

### Pitfall 4: Exit Code Not Propagating

**What goes wrong:** CLI returns 0 even on errors.
**Why it happens:** Exception caught but `typer.Exit(code=1)` not raised.
**How to avoid:** Global exception handler that always sets exit code on error.
**Warning signs:** Shell scripts can't detect CLI failures.

### Pitfall 5: Configuration Precedence Ignored

**What goes wrong:** CLI flags don't override config file values.
**Why it happens:** Config loaded after CLI parsing, or wrong merge order.
**How to avoid:** Merge in order: defaults < config file < env vars < CLI flags.
**Warning signs:** Users report CLI flags being ignored.

### Pitfall 6: Relative Path Storage in Config

**What goes wrong:** Paths work on one machine but break on another.
**Why it happens:** Relative paths stored without resolution.
**How to avoid:** Always resolve paths relative to config file location or use absolute paths.
**Warning signs:** "File not found" errors on paths that exist.

## Code Examples

### Complete pyproject.toml

```toml
# Source: Python Packaging Guide
[build-system]
requires = ["setuptools>=69", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "gsift"
version = "0.1.0"
description = "Semantic search for Google Drive"
readme = "README.md"
requires-python = ">=3.10"
license = {text = "MIT"}
authors = [
    {name = "Your Name", email = "you@example.com"}
]
classifiers = [
    "Development Status :: 3 - Alpha",
    "Environment :: Console",
    "Intended Audience :: Developers",
    "License :: OSI Approved :: MIT License",
    "Programming Language :: Python :: 3",
    "Programming Language :: Python :: 3.10",
    "Programming Language :: Python :: 3.11",
    "Programming Language :: Python :: 3.12",
]
dependencies = [
    "sqlalchemy>=2.0.40",
    "chromadb>=1.4.0",
    "typer[all]>=0.21.0",
    "platformdirs>=4.5.0",
    "pyyaml>=6.0",
    "pydantic>=2.10.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0.0",
    "pytest-cov>=4.0.0",
    "ruff>=0.4.0",
    "mypy>=1.10.0",
]

[project.scripts]
gsift = "gsift.cli.main:cli"

[project.urls]
Homepage = "https://github.com/yourname/gsift"
Documentation = "https://github.com/yourname/gsift#readme"
Repository = "https://github.com/yourname/gsift"

[tool.setuptools.packages.find]
where = ["src"]

[tool.ruff]
line-length = 100
target-version = "py310"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP"]

[tool.mypy]
python_version = "3.10"
strict = true
warn_return_any = true
warn_unused_ignores = true
```

### Package __init__.py

```python
# src/gsift/__init__.py
"""gsift: Semantic search for Google Drive."""

__version__ = "0.1.0"
__all__ = ["__version__"]
```

### Package __main__.py

```python
# src/gsift/__main__.py
"""Allow running with python -m gsift."""

from gsift.cli.main import cli

if __name__ == "__main__":
    cli()
```

### SQLite Store Implementation

```python
# src/gsift/storage/metadata.py
"""SQLite metadata store implementation."""

from pathlib import Path
from typing import Optional, List
from datetime import datetime
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from gsift.storage.models import Base, File, ProcessingStatus


class SQLiteMetadataStore:
    """SQLite implementation of metadata storage."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.engine = create_engine(
            f"sqlite:///{db_path}",
            echo=False,
            connect_args={"check_same_thread": False}  # Required for SQLite
        )

    def initialize(self) -> None:
        """Create tables if not exists."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        Base.metadata.create_all(self.engine)

    def get_file(self, file_id: str) -> Optional[dict]:
        """Retrieve file metadata by ID."""
        with Session(self.engine) as session:
            stmt = select(File).where(File.file_id == file_id)
            result = session.scalars(stmt).first()
            if result:
                return {
                    "file_id": result.file_id,
                    "name": result.name,
                    "mime_type": result.mime_type,
                    "path": result.path,
                }
            return None

    def upsert_file(self, file_id: str, metadata: dict) -> None:
        """Insert or update file metadata."""
        with Session(self.engine) as session:
            existing = session.get(File, file_id)
            if existing:
                for key, value in metadata.items():
                    if hasattr(existing, key):
                        setattr(existing, key, value)
            else:
                file = File(file_id=file_id, **metadata)
                session.add(file)
            session.commit()

    def list_pending(self, limit: int = 100) -> List[dict]:
        """Get files pending processing."""
        with Session(self.engine) as session:
            stmt = (
                select(File)
                .join(ProcessingStatus)
                .where(ProcessingStatus.status == "pending")
                .limit(limit)
            )
            results = session.scalars(stmt).all()
            return [{"file_id": f.file_id, "name": f.name} for f in results]
```

### ChromaDB Vector Store Implementation

```python
# src/gsift/storage/vectors.py
"""ChromaDB vector store implementation."""

from pathlib import Path
from typing import List, Optional
import chromadb


class ChromaVectorStore:
    """ChromaDB implementation of vector storage."""

    def __init__(self, data_dir: Path, collection_name: str = "gsift_documents"):
        self.data_dir = data_dir
        self.collection_name = collection_name
        self._client: Optional[chromadb.PersistentClient] = None
        self._collection: Optional[chromadb.Collection] = None

    def initialize(self) -> None:
        """Initialize ChromaDB collection."""
        chroma_path = self.data_dir / "chroma"
        chroma_path.mkdir(parents=True, exist_ok=True)

        self._client = chromadb.PersistentClient(path=str(chroma_path))
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"}
        )

    @property
    def collection(self) -> chromadb.Collection:
        """Get the ChromaDB collection."""
        if self._collection is None:
            raise RuntimeError("VectorStore not initialized. Call initialize() first.")
        return self._collection

    def add(self, file_id: str, embedding: List[float], metadata: dict) -> None:
        """Add embedding with metadata."""
        self.collection.upsert(
            ids=[file_id],
            embeddings=[embedding],
            metadatas=[metadata]
        )

    def query(
        self,
        embedding: List[float],
        n_results: int = 10,
        where: Optional[dict] = None
    ) -> List[dict]:
        """Query similar embeddings."""
        results = self.collection.query(
            query_embeddings=[embedding],
            n_results=n_results,
            where=where
        )

        # Format results
        formatted = []
        for i, file_id in enumerate(results["ids"][0]):
            formatted.append({
                "file_id": file_id,
                "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                "distance": results["distances"][0][i] if results["distances"] else None,
            })
        return formatted

    def delete(self, file_id: str) -> None:
        """Remove embedding by file ID."""
        self.collection.delete(ids=[file_id])
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| declarative_base() function | DeclarativeBase class | SQLAlchemy 2.0 (2023) | Better type checking, IDE support |
| Column() | mapped_column() | SQLAlchemy 2.0 (2023) | Required for Mapped[] annotations |
| relationship() backref | relationship() back_populates | SQLAlchemy 2.0 (2023) | Explicit is better; backref deprecated |
| ABC for interfaces | Protocol | Python 3.8+ (PEP 544) | Structural typing, no inheritance needed |
| appdirs | platformdirs | 2021 | appdirs unmaintained, platformdirs is fork |
| setup.py | pyproject.toml | PEP 517/518 | Declarative config, build system agnostic |

**Deprecated/outdated:**
- `declarative_base()`: Use `DeclarativeBase` class instead
- `Column()`: Use `mapped_column()` with `Mapped[]` types
- `relationship(backref=...)`: Use explicit `back_populates` on both sides
- `appdirs`: Use `platformdirs` (maintained fork)
- `setup.py`/`setup.cfg`: Use `pyproject.toml` with setuptools

## Open Questions

1. **Environment Variable Names**
   - What we know: Config uses YAML, CLI flags override
   - What's unclear: Exact env var names for secrets (GSIFT_SERVICE_ACCOUNT_PATH?)
   - Recommendation: Use GSIFT_ prefix for all env vars, document in config schema

2. **Profile Directory Isolation**
   - What we know: Profiles stored in `~/.local/share/gsift/<profile>/`
   - What's unclear: Should each profile have separate SQLite + ChromaDB, or shared SQLite?
   - Recommendation: Fully separate - each profile gets its own metadata.db and chroma/ directory

3. **Secrets Storage**
   - What we know: User decision says "env vars preferred, file permissions checked"
   - What's unclear: Exact implementation for service account key paths
   - Recommendation: Service account path in config.yaml or GSIFT_SERVICE_ACCOUNT_PATH env var, validate file exists and permissions are restrictive (600)

## Sources

### Primary (HIGH confidence)
- [Python Packaging User Guide - src-layout](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/) - Project structure
- [Python Packaging User Guide - pyproject.toml](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/) - Package configuration
- [SQLAlchemy 2.0 ORM Quick Start](https://docs.sqlalchemy.org/en/20/orm/quickstart.html) - DeclarativeBase, Mapped, mapped_column
- [Typer Terminating](https://typer.tiangolo.com/tutorial/terminating/) - Exit codes
- [Typer Exceptions](https://typer.tiangolo.com/tutorial/exceptions/) - Error handling
- [ChromaDB Cookbook - Storage Layout](https://cookbook.chromadb.dev/core/storage-layout/) - Persistent storage structure
- [platformdirs GitHub](https://github.com/tox-dev/platformdirs) - v4.5.1, XDG directories
- [Python typing - Protocols](https://typing.python.org/en/latest/spec/protocol.html) - Structural subtyping
- [Python abc module](https://docs.python.org/3/library/abc.html) - Abstract base classes

### Secondary (MEDIUM confidence)
- [Cosmic Python - Repository Pattern](https://www.cosmicpython.com/book/chapter_02_repository.html) - ABC interface patterns
- [Real Python - Python Protocol](https://realpython.com/python-protocol/) - Protocol best practices
- [Medium - SQLAlchemy 2.0 DeclarativeBase](https://medium.com/@azizmarzouki/embracing-modern-sqlalchemy-2-0-declarativebase-mapped-and-beyond-ef8bcba1e79c) - Modern ORM patterns
- [PyOpenSci Python Package Guide](https://www.pyopensci.org/python-package-guide/package-structure-code/python-package-structure.html) - Package structure

### Tertiary (LOW confidence)
- Stack patterns inferred from prior project research (STACK.md, ARCHITECTURE.md)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - All libraries verified via official docs and PyPI
- Architecture: HIGH - Patterns from official SQLAlchemy 2.0 docs, Typer docs
- Pitfalls: MEDIUM - Some inferred from general Python packaging experience

**Research date:** 2026-02-02
**Valid until:** 2026-03-02 (30 days - stable libraries)
