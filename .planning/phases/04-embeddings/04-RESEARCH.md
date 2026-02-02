# Phase 4: Embeddings - Research

**Researched:** 2026-02-02
**Domain:** Local embedding generation with sentence-transformers, ChromaDB integration
**Confidence:** HIGH

## Summary

This research covers embedding generation for the gsift semantic search pipeline. The phase integrates sentence-transformers for local, free embedding generation with the existing ChromaDB vector store created in Phase 1.

The standard approach uses:
- **sentence-transformers** (v5.2.2) for local embedding generation with automatic GPU detection (CUDA/MPS/CPU)
- **all-MiniLM-L6-v2** as the recommended model (384 dimensions, 5x faster than alternatives, good quality)
- **Content hashing** via hashlib SHA256 for change detection to avoid unnecessary re-embedding
- **ChromaDB upsert** for storing embeddings with metadata, with dimension validation on startup

The user decisions lock: local sentence-transformers (no API costs), combined path+name+summary input, hash-based change detection, and `gsift process --embed` / `gsift embed` CLI commands.

**Primary recommendation:** Use `all-MiniLM-L6-v2` model (384 dimensions), compose embedding text as `{full_path}\n{filename}\n{summary}`, store content hash for change detection, and validate ChromaDB collection dimensions on startup.

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| sentence-transformers | >=5.2.0 | Local embedding generation | Industry standard, 15k+ pretrained models, auto GPU detection |
| torch | >=2.0.0 | Backend for sentence-transformers | Required dependency, handles CUDA/MPS/CPU |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| hashlib | stdlib | Content hashing for change detection | Always (no install needed) |
| numpy | (transitive) | Array operations for embeddings | Comes with sentence-transformers |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| all-MiniLM-L6-v2 | all-mpnet-base-v2 | MPNet is ~15% more accurate but 5x slower, 768 dims vs 384 |
| all-MiniLM-L6-v2 | gte-multilingual-base | Better multilingual support but larger (305M params) |
| all-MiniLM-L6-v2 | static-retrieval-mrl-en-v1 | Orders of magnitude faster but lower quality |

**Installation:**
```bash
pip install sentence-transformers>=5.2.0
```

**Note:** sentence-transformers will install torch as a dependency. For GPU support:
- CUDA: Install PyTorch with CUDA (follow pytorch.org instructions)
- MPS (Apple Silicon): Works automatically with PyTorch 2.0+

## Architecture Patterns

### Recommended Project Structure

```
src/gsift/
├── embedding/           # NEW: Embedding module
│   ├── __init__.py
│   ├── embedder.py     # EmbeddingService class
│   └── models.py       # EmbeddingConfig, EmbeddingResult
├── storage/
│   └── models.py       # Add embedding_hash, embedding_status to ProcessingStatus
└── cli/
    └── main.py         # Add --embed flag to process, add embed command
```

### Pattern 1: EmbeddingConfig Following LLMConfig Pattern

**What:** Pydantic config model for embedding settings, mirroring LLMConfig structure.
**When to use:** Profile-level embedding configuration.

```python
# Source: gsift existing pattern in core/config.py
from pydantic import BaseModel, Field

class EmbeddingConfig(BaseModel):
    """Embedding configuration for a profile."""

    model: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        description="Sentence-transformers model identifier",
    )
    batch_size: int = Field(
        default=32,
        description="Batch size for encoding (32 for GPU, 8-16 for CPU)",
    )
    device: str | None = Field(
        default=None,
        description="Device override (cuda, mps, cpu). None = auto-detect",
    )
```

### Pattern 2: Content Composition Format

**What:** Combine path, name, and summary into embedding input text.
**When to use:** Before generating embeddings for any file.

```python
# Recommended format for embedding input composition
def compose_embedding_text(path: str, name: str, summary: str) -> str:
    """Compose text for embedding from file metadata.

    Format separates components with newlines for clear structure.
    Full path provides folder context for semantic search.

    Args:
        path: Full folder path (e.g., "/Projects/2024/Reports")
        name: Filename (e.g., "Q4_Summary.docx")
        summary: LLM-generated summary

    Returns:
        Combined text for embedding
    """
    return f"{path}\n{name}\n{summary}"
```

### Pattern 3: Hash-Based Change Detection

**What:** SHA256 hash of embedding input to detect when re-embedding is needed.
**When to use:** Before embedding to check if content has changed.

```python
# Source: Python hashlib documentation
import hashlib

def compute_embedding_hash(text: str) -> str:
    """Compute SHA256 hash of embedding input text.

    Args:
        text: The composed embedding text (path + name + summary)

    Returns:
        Hex digest of SHA256 hash (64 characters)
    """
    return hashlib.sha256(text.encode('utf-8')).hexdigest()
```

### Pattern 4: Device Auto-Detection

**What:** Let sentence-transformers handle GPU/CPU selection automatically.
**When to use:** Unless user explicitly specifies device in config.

```python
# Source: sentence-transformers documentation
from sentence_transformers import SentenceTransformer

def create_model(model_name: str, device: str | None = None) -> SentenceTransformer:
    """Create embedding model with automatic device detection.

    Args:
        model_name: Model identifier (e.g., "sentence-transformers/all-MiniLM-L6-v2")
        device: Optional device override. If None, auto-detects:
                1. CUDA if available
                2. MPS (Apple Silicon) if available
                3. CPU as fallback

    Returns:
        Initialized SentenceTransformer model
    """
    # sentence-transformers auto-detects device when device=None
    return SentenceTransformer(model_name, device=device)
```

### Pattern 5: Batch Encoding with Progress

**What:** Process multiple files in batches with memory-efficient encoding.
**When to use:** When embedding many files at once.

```python
# Source: sentence-transformers encode() documentation
from sentence_transformers import SentenceTransformer
from typing import List

def encode_batch(
    model: SentenceTransformer,
    texts: List[str],
    batch_size: int = 32,
) -> List[List[float]]:
    """Encode texts to embeddings in batches.

    Args:
        model: Initialized SentenceTransformer
        texts: List of texts to encode
        batch_size: Batch size (32 for GPU, 8-16 for CPU)

    Returns:
        List of embedding vectors
    """
    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=True,  # Progress bar for CLI
        convert_to_numpy=True,   # Returns numpy array
    )
    return embeddings.tolist()  # ChromaDB expects Python lists
```

### Pattern 6: ChromaDB Dimension Validation

**What:** Validate embedding dimensions match collection on startup.
**When to use:** When initializing embedding service with existing collection.

```python
# Source: ChromaDB FAQ - dimension mismatch handling
import chromadb

def validate_collection_dimensions(
    collection: chromadb.Collection,
    expected_dim: int,
) -> None:
    """Validate collection dimensions match expected model dimensions.

    ChromaDB locks collection dimensions on first add. If switching models,
    the collection must be recreated.

    Args:
        collection: ChromaDB collection
        expected_dim: Expected embedding dimensions (e.g., 384 for MiniLM)

    Raises:
        ValueError: If dimensions mismatch
    """
    # Check if collection has embeddings
    count = collection.count()
    if count == 0:
        return  # Empty collection, will be set on first add

    # Get a sample embedding to check dimensions
    sample = collection.peek(limit=1)
    if sample["embeddings"] and sample["embeddings"][0]:
        actual_dim = len(sample["embeddings"][0])
        if actual_dim != expected_dim:
            raise ValueError(
                f"Collection has {actual_dim}-dimensional embeddings but model "
                f"produces {expected_dim}-dimensional embeddings. "
                f"Delete the collection to switch models: "
                f"gsift reset --vectors"
            )
```

### Anti-Patterns to Avoid

- **Truncating input before embedding:** The user explicitly wants full content; let the model's max sequence length (512 tokens for MiniLM) handle truncation naturally.
- **Re-embedding unchanged content:** Always check hash before embedding; embedding is CPU/GPU intensive.
- **Hardcoding batch size:** CPU and GPU have very different optimal batch sizes (8-16 vs 32-128).
- **Ignoring dimension mismatches:** ChromaDB will reject mismatched embeddings; validate on startup.
- **Converting to tensor for ChromaDB:** ChromaDB expects Python lists, not torch tensors.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| GPU detection | Manual CUDA/MPS checks | sentence-transformers auto-detection | Handles edge cases, device availability checks |
| Embedding model | Custom neural network | Pretrained sentence-transformers models | 15k+ models, optimized, tested |
| Batch processing | Manual chunking | encode() with batch_size parameter | Handles memory, progress bars |
| Change detection | Custom diff logic | SHA256 hash comparison | Simple, deterministic, fast |
| Vector normalization | Manual L2 norm | encode(normalize_embeddings=True) | Model-aware, handles edge cases |

**Key insight:** Embedding generation is computationally intensive. Use the optimized encode() method with batching rather than embedding one-by-one. Hash comparison is cheap; re-embedding is expensive.

## Common Pitfalls

### Pitfall 1: Model Download on First Use

**What goes wrong:** First embedding call blocks while downloading model (can be 100+ MB).
**Why it happens:** sentence-transformers downloads models on first instantiation.
**How to avoid:** Document that first run will download model. Consider model preload in setup.
**Warning signs:** Long delay on first `gsift embed` call.

### Pitfall 2: ChromaDB Dimension Mismatch After Model Change

**What goes wrong:** `InvalidDimensionException: Embedding dimension 384 does not match collection dimensionality 768`.
**Why it happens:** User changes embedding model in config, but collection was created with different model.
**How to avoid:** Validate dimensions on startup, provide clear error message with resolution steps.
**Warning signs:** Error only appears after config change, not on fresh install.

### Pitfall 3: Memory Exhaustion with Large Batches on CPU

**What goes wrong:** Out of memory error during encoding.
**Why it happens:** Default batch size (32) may be too large for CPU with limited RAM.
**How to avoid:** Use smaller batch size for CPU (8-16), or auto-detect and adjust.
**Warning signs:** Process killed, MemoryError, slow performance with swapping.

### Pitfall 4: Embedding Folders Instead of Files

**What goes wrong:** Attempting to embed folder entries that have no summary.
**Why it happens:** Folders are indexed in metadata but don't have extractable content.
**How to avoid:** Filter for files only (check mime_type != 'application/vnd.google-apps.folder').
**Warning signs:** Empty summaries, errors about missing content.

### Pitfall 5: ChromaDB Upsert Without Embedding Function

**What goes wrong:** ChromaDB uses default embedding function, creating duplicate embeddings.
**Why it happens:** If you provide embeddings directly but collection was created with embedding_function.
**How to avoid:** Create collection without embedding function when providing pre-computed embeddings.
**Warning signs:** Search results don't match expectations, dimension mismatches.

### Pitfall 6: Hash Not Updated After Re-embedding

**What goes wrong:** File gets re-embedded on every run despite no changes.
**Why it happens:** Hash updated in memory but not committed to database.
**How to avoid:** Always update hash in same transaction as marking embedding complete.
**Warning signs:** Unnecessary re-embedding, slow performance.

## Code Examples

### Complete Embedder Class

```python
# src/gsift/embedding/embedder.py
"""Embedding generation service using sentence-transformers."""

import hashlib
import logging
from dataclasses import dataclass
from typing import Optional

from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

# Model dimension lookup (common models)
MODEL_DIMENSIONS = {
    "sentence-transformers/all-MiniLM-L6-v2": 384,
    "sentence-transformers/all-mpnet-base-v2": 768,
    "sentence-transformers/multi-qa-MiniLM-L6-dot-v1": 384,
}

@dataclass
class EmbeddingResult:
    """Result of embedding generation."""
    file_id: str
    embedding: list[float]
    content_hash: str
    success: bool
    error: Optional[str] = None


class EmbeddingService:
    """Generate embeddings from file metadata and summaries."""

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        device: Optional[str] = None,
        batch_size: int = 32,
    ) -> None:
        """Initialize embedding service.

        Args:
            model_name: sentence-transformers model identifier
            device: Device override (None = auto-detect)
            batch_size: Batch size for encoding
        """
        self._model_name = model_name
        self._device = device
        self._batch_size = batch_size
        self._model: Optional[SentenceTransformer] = None

    @property
    def model(self) -> SentenceTransformer:
        """Lazy-load the embedding model."""
        if self._model is None:
            logger.info(f"Loading embedding model: {self._model_name}")
            self._model = SentenceTransformer(
                self._model_name,
                device=self._device,
            )
            logger.info(f"Model loaded on device: {self._model.device}")
        return self._model

    @property
    def dimensions(self) -> int:
        """Get embedding dimensions for the model."""
        # Try lookup first to avoid loading model
        if self._model_name in MODEL_DIMENSIONS:
            return MODEL_DIMENSIONS[self._model_name]
        # Fall back to checking loaded model
        return self.model.get_sentence_embedding_dimension()

    def compose_text(self, path: str, name: str, summary: str) -> str:
        """Compose embedding input text from file metadata.

        Args:
            path: Full folder path
            name: Filename
            summary: LLM-generated summary

        Returns:
            Combined text for embedding
        """
        return f"{path}\n{name}\n{summary}"

    def compute_hash(self, text: str) -> str:
        """Compute SHA256 hash of text.

        Args:
            text: Text to hash

        Returns:
            Hex digest (64 chars)
        """
        return hashlib.sha256(text.encode('utf-8')).hexdigest()

    def embed_one(
        self,
        file_id: str,
        path: str,
        name: str,
        summary: str,
    ) -> EmbeddingResult:
        """Generate embedding for a single file.

        Args:
            file_id: File identifier
            path: Full folder path
            name: Filename
            summary: LLM-generated summary

        Returns:
            EmbeddingResult with embedding vector
        """
        if not summary or not summary.strip():
            return EmbeddingResult(
                file_id=file_id,
                embedding=[],
                content_hash="",
                success=False,
                error="Empty summary",
            )

        try:
            text = self.compose_text(path, name, summary)
            content_hash = self.compute_hash(text)

            embedding = self.model.encode(
                text,
                convert_to_numpy=True,
            ).tolist()

            return EmbeddingResult(
                file_id=file_id,
                embedding=embedding,
                content_hash=content_hash,
                success=True,
            )
        except Exception as e:
            return EmbeddingResult(
                file_id=file_id,
                embedding=[],
                content_hash="",
                success=False,
                error=str(e),
            )

    def embed_batch(
        self,
        items: list[tuple[str, str, str, str]],  # (file_id, path, name, summary)
    ) -> list[EmbeddingResult]:
        """Generate embeddings for multiple files.

        Args:
            items: List of (file_id, path, name, summary) tuples

        Returns:
            List of EmbeddingResult objects
        """
        results = []
        texts = []
        valid_items = []

        # Prepare batch
        for file_id, path, name, summary in items:
            if not summary or not summary.strip():
                results.append(EmbeddingResult(
                    file_id=file_id,
                    embedding=[],
                    content_hash="",
                    success=False,
                    error="Empty summary",
                ))
                continue

            text = self.compose_text(path, name, summary)
            texts.append(text)
            valid_items.append((file_id, text))

        if not texts:
            return results

        try:
            # Batch encode
            embeddings = self.model.encode(
                texts,
                batch_size=self._batch_size,
                show_progress_bar=len(texts) > 10,
                convert_to_numpy=True,
            )

            # Build results
            for i, (file_id, text) in enumerate(valid_items):
                results.append(EmbeddingResult(
                    file_id=file_id,
                    embedding=embeddings[i].tolist(),
                    content_hash=self.compute_hash(text),
                    success=True,
                ))

        except Exception as e:
            # If batch fails, return error for all
            for file_id, _ in valid_items:
                results.append(EmbeddingResult(
                    file_id=file_id,
                    embedding=[],
                    content_hash="",
                    success=False,
                    error=str(e),
                ))

        return results
```

### Database Schema Additions

```python
# Addition to src/gsift/storage/models.py
class ProcessingStatus(Base):
    # ... existing fields ...

    # Embedding status tracking (NEW)
    embedding_status: Mapped[str] = mapped_column(String(16), default="pending")
    embedding_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    embedding_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
```

### CLI Integration Pattern

```python
# Addition to gsift process command
@app.command()
def process(
    ctx: typer.Context,
    embed: bool = typer.Option(
        False, "--embed", help="Also generate embeddings after summarization"
    ),
    # ... existing options ...
) -> None:
    """Extract content, generate summaries, and optionally embeddings."""
    # After summarization succeeds:
    if embed and summary_result.success:
        embedding_result = embedder.embed_one(
            file_id=file.file_id,
            path=file.path,
            name=file.name,
            summary=summary_result.summary,
        )
        if embedding_result.success:
            vector_store.add(
                file_id=file.file_id,
                embedding=embedding_result.embedding,
                metadata={"path": file.path, "name": file.name},
            )
            metadata_store.update_embedding_status(
                file_id=file.file_id,
                status="completed",
                content_hash=embedding_result.content_hash,
            )
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| OpenAI embeddings API | Local sentence-transformers | 2024+ | Free, private, no rate limits |
| Universal Sentence Encoder | sentence-transformers models | 2020+ | Better quality, PyTorch native |
| FP32 embeddings | FP16/quantized options | 2024+ | 50% memory reduction |
| Manual device selection | Auto-detection (cuda/mps/cpu) | sentence-transformers 3.0+ | Simpler code, portable |

**Deprecated/outdated:**
- `SentenceTransformer.encode()` with `convert_to_tensor=True` for ChromaDB: Use `convert_to_numpy=True` then `.tolist()`
- Manual GPU detection code: sentence-transformers handles this automatically

## Open Questions

1. **Optimal Batch Size Selection**
   - What we know: 32 is default, GPU can handle 64-128, CPU needs 8-16
   - What's unclear: Exact memory/performance tradeoff for this specific model
   - Recommendation: Start with 32, document that users can tune via config

2. **Model Dimension Persistence**
   - What we know: Need to track which model was used to create embeddings
   - What's unclear: Where to store this (config? database? ChromaDB metadata?)
   - Recommendation: Store model name in collection metadata, validate on startup

3. **Partial Re-embedding on Model Change**
   - What we know: Dimension mismatch requires full re-embed
   - What's unclear: Should we auto-delete and recreate, or require explicit reset?
   - Recommendation: Require explicit `gsift reset --vectors` to prevent accidental data loss

## Sources

### Primary (HIGH confidence)
- [sentence-transformers documentation](https://sbert.net/) - API reference, encode() parameters
- [sentence-transformers on PyPI](https://pypi.org/project/sentence-transformers/) - Version 5.2.2, dependencies
- [ChromaDB Embedding Functions](https://docs.trychroma.com/docs/embeddings/embedding-functions) - Custom embedding functions
- [ChromaDB FAQ](https://cookbook.chromadb.dev/faq/) - Dimension mismatch handling
- [Python hashlib documentation](https://docs.python.org/3/library/hashlib.html) - SHA256 for change detection

### Secondary (MEDIUM confidence)
- [sentence-transformers pretrained models](https://www.sbert.net/docs/sentence_transformer/pretrained_models.html) - Model comparison
- [all-MiniLM-L6-v2 on Hugging Face](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) - Model specs
- [Milvus AI Quick Reference](https://milvus.io/ai-quick-reference/) - Batch processing best practices

### Tertiary (LOW confidence)
- Community discussions on optimal batch sizes
- WebSearch results on memory optimization patterns

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - Official docs, PyPI verified
- Architecture: HIGH - Based on existing gsift patterns (LLMConfig, summarizer)
- Pitfalls: MEDIUM - Mix of official docs and community experience

**Research date:** 2026-02-02
**Valid until:** 2026-03-02 (30 days - stable libraries)
