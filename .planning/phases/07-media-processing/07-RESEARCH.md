# Phase 7: Media Processing - Research

**Researched:** 2026-02-03
**Domain:** Image description via vision models, video transcription via Whisper, format handling
**Confidence:** HIGH

## Summary

This phase extends the existing extraction/summarization pipeline to handle media files (images and videos). The research confirms a clear architecture: use LiteLLM's vision capabilities for image descriptions (matching the existing LLM pattern), local Whisper for video audio transcription, and Pillow with plugins for broad image format support.

The standard approach:
- **Image Description:** LiteLLM vision API (same provider abstraction as text summarization) with base64-encoded images
- **Video Transcription:** Local `openai-whisper` or `faster-whisper` for audio extraction and transcription with timestamps
- **Image Formats:** Pillow + pillow-heif for HEIC, rawpy for RAW camera formats (CR2, NEF, ARW)
- **Video Formats:** MoviePy/ffmpeg for audio extraction from MP4, MOV, AVI, WebM
- **Animated GIFs:** Pillow ImageSequence for frame iteration

User decisions lock: audio-first video approach (not frame sampling), local Whisper (not cloud API), OCR priority for document-like images, and VisionConfig following LLMConfig pattern.

**Primary recommendation:** Create MediaExtractor class with separate handlers for images and videos, following the existing Extractor Protocol pattern. Use VisionConfig (parallel to LLMConfig) for vision model settings, and leverage the existing summarization flow to store descriptions in the `summary` field.

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| litellm | >=1.81.6 | Vision model API (image descriptions) | Already in project, supports vision for Claude/GPT-4V/Gemini |
| openai-whisper | >=20250625 | Local audio transcription | MIT license, local (no API costs), timestamp support |
| pillow | >=11.0.0 | Core image handling | Industry standard, extensive format support |
| pillow-heif | >=1.2.0 | HEIC/HEIF format support | Plugin for Pillow, handles Apple photos |
| moviepy | >=2.0.0 | Video processing, audio extraction | Python-native ffmpeg wrapper, simple API |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| rawpy | >=0.26.0 | Camera RAW format support | CR2, NEF, ARW conversion to RGB |
| pydub | >=0.25.0 | Audio silence detection | Check if video has audio before transcription |
| faster-whisper | >=1.0.0 | 4x faster transcription | Alternative to openai-whisper for performance |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| openai-whisper | faster-whisper | 4x faster, lower memory, but requires CTranslate2/CUDA setup |
| openai-whisper | whisper-timestamped | Word-level timestamps, but more dependencies |
| moviepy | ffmpeg-python | Lower-level, more control, but more complex API |
| pydub | moviepy | Simpler silence detection, but additional dependency |

**Installation:**
```bash
# Core dependencies
pip install openai-whisper pillow pillow-heif moviepy pydub

# Optional for RAW format support
pip install rawpy

# Optional for faster transcription (GPU recommended)
pip install faster-whisper

# System dependency (required by Whisper and MoviePy)
# Ubuntu/Debian: apt install ffmpeg
# macOS: brew install ffmpeg
```

**Note:** ffmpeg must be installed separately at the system level. Whisper requires ffmpeg for audio processing.

## Architecture Patterns

### Recommended Project Structure

```
src/gsift/
├── extraction/
│   ├── __init__.py          # Add MediaExtractor export
│   ├── base.py              # Existing - ExtractionResult, Extractor Protocol
│   ├── workspace.py         # Existing - Google Workspace files
│   ├── binary.py            # Existing - PDF/DOCX
│   ├── media.py             # NEW: MediaExtractor class
│   └── summarizer.py        # Existing - reuse for media descriptions
├── core/
│   └── config.py            # Add VisionConfig, MediaConfig
└── cli/
    └── main.py              # Update process command for media
```

### Pattern 1: VisionConfig Following LLMConfig Pattern

**What:** Pydantic config model for vision settings, parallel to existing LLMConfig.
**When to use:** Profile-level vision model configuration.

```python
# Source: Existing LLMConfig pattern in core/config.py
from pydantic import BaseModel, Field

class VisionConfig(BaseModel):
    """Vision model configuration for image descriptions."""

    model: str = Field(
        default="claude-sonnet-4-20250514",
        description="LiteLLM model identifier with vision support",
    )
    max_tokens: int = Field(
        default=500,
        description="Max tokens for image description",
    )
    temperature: float = Field(
        default=0.3,
        description="Lower temp for consistent descriptions",
    )
    enabled: bool = Field(
        default=True,
        description="Enable/disable media processing",
    )


class MediaConfig(BaseModel):
    """Media processing configuration."""

    vision: VisionConfig = Field(
        default_factory=VisionConfig,
        description="Vision model settings for images",
    )
    whisper_model: str = Field(
        default="base",
        description="Whisper model size: tiny, base, small, medium, large, turbo",
    )
    max_video_duration: int = Field(
        default=3600,
        description="Max video duration in seconds (default 1 hour)",
    )
```

### Pattern 2: LiteLLM Vision API for Image Description

**What:** Use LiteLLM's vision capabilities with base64-encoded images.
**When to use:** All image description generation.

```python
# Source: LiteLLM vision docs - https://docs.litellm.ai/docs/completion/vision
import base64
import litellm
from pathlib import Path

def describe_image(
    image_path: Path,
    filename: str,
    folder_path: str,
    model: str = "claude-sonnet-4-20250514",
    max_tokens: int = 500,
) -> str:
    """Generate description for an image using vision model.

    Args:
        image_path: Local path to downloaded image
        filename: Original filename (provides context)
        folder_path: Folder path (provides context)
        model: LiteLLM model identifier with vision support
        max_tokens: Max response tokens

    Returns:
        Generated description text
    """
    # Read and encode image
    with open(image_path, "rb") as f:
        image_data = base64.b64encode(f.read()).decode("utf-8")

    # Determine MIME type from extension
    ext = image_path.suffix.lower()
    mime_map = {
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".png": "image/png", ".gif": "image/gif",
        ".webp": "image/webp", ".heic": "image/heic",
        ".tiff": "image/tiff", ".tif": "image/tiff",
    }
    mime_type = mime_map.get(ext, "image/jpeg")

    # Context-aware prompt
    prompt = f"""Describe this image comprehensively for search indexing.

Context:
- Filename: {filename}
- Location: {folder_path}

Include in your description:
1. Main subject and objects visible
2. Any text visible in the image (OCR) - this is critical for screenshots and documents
3. Scene context, colors, and layout
4. For document-like images: prioritize extracting all visible text
5. Describe people generically (e.g., "a woman presenting") without identification
6. Note any quality issues (blurry, dark, etc.) if relevant

For screenshots or document scans, focus primarily on transcribing all visible text.

Provide a detailed 1-2 paragraph description."""

    response = litellm.completion(
        model=model,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime_type};base64,{image_data}",
                        }
                    }
                ]
            }
        ],
        max_tokens=max_tokens,
    )

    return response.choices[0].message.content
```

### Pattern 3: Whisper Audio Transcription with Timestamps

**What:** Local Whisper transcription with segment-level timestamps.
**When to use:** Video audio transcription.

```python
# Source: OpenAI Whisper GitHub - https://github.com/openai/whisper
import whisper
from pathlib import Path

def transcribe_audio(
    audio_path: Path,
    model_size: str = "base",
) -> dict:
    """Transcribe audio file with timestamps.

    Args:
        audio_path: Path to audio file (wav, mp3, etc.)
        model_size: Whisper model size (tiny, base, small, medium, large, turbo)

    Returns:
        Dict with 'text' (full transcript) and 'segments' (with timestamps)
    """
    model = whisper.load_model(model_size)
    result = model.transcribe(str(audio_path))

    # Format with timestamps
    formatted_segments = []
    for segment in result.get("segments", []):
        start = segment["start"]
        end = segment["end"]
        text = segment["text"].strip()
        formatted_segments.append(f"[{_format_time(start)} -> {_format_time(end)}] {text}")

    return {
        "text": result["text"],
        "segments": formatted_segments,
        "formatted": "\n".join(formatted_segments),
    }

def _format_time(seconds: float) -> str:
    """Format seconds as MM:SS or HH:MM:SS."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"
```

### Pattern 4: Audio Extraction from Video

**What:** Extract audio track from video file using MoviePy.
**When to use:** Before Whisper transcription.

```python
# Source: MoviePy docs + WebSearch results
from moviepy import VideoFileClip
from pathlib import Path
import tempfile

def extract_audio(video_path: Path) -> Path:
    """Extract audio from video file.

    Args:
        video_path: Path to video file

    Returns:
        Path to extracted audio file (wav format)
    """
    with VideoFileClip(str(video_path)) as video:
        # Check if video has audio
        if video.audio is None:
            raise ValueError("Video has no audio track")

        # Create temp file for audio
        audio_path = Path(tempfile.mktemp(suffix=".wav"))
        video.audio.write_audiofile(
            str(audio_path),
            codec="pcm_s16le",  # WAV format
            fps=16000,  # 16kHz for Whisper
            verbose=False,
            logger=None,
        )

    return audio_path
```

### Pattern 5: Silent Video Detection

**What:** Check if video has meaningful audio before transcription.
**When to use:** Skip transcription for silent/music-only videos.

```python
# Source: pydub docs - https://github.com/jiaaro/pydub
from pydub import AudioSegment
from pydub.silence import detect_nonsilent
from pathlib import Path

def has_speech(audio_path: Path, min_silence_len: int = 1000, silence_thresh: int = -40) -> bool:
    """Check if audio file contains speech (non-silent content).

    Args:
        audio_path: Path to audio file
        min_silence_len: Minimum silence length in ms to consider
        silence_thresh: dB threshold below which is considered silence

    Returns:
        True if audio has non-silent portions
    """
    audio = AudioSegment.from_file(str(audio_path))
    nonsilent_ranges = detect_nonsilent(
        audio,
        min_silence_len=min_silence_len,
        silence_thresh=silence_thresh,
    )
    # Consider it has speech if more than 10% is non-silent
    if not nonsilent_ranges:
        return False
    total_nonsilent = sum(end - start for start, end in nonsilent_ranges)
    return total_nonsilent > len(audio) * 0.1
```

### Pattern 6: Animated GIF Frame Extraction

**What:** Extract key frames from animated GIFs for description.
**When to use:** Processing animated GIFs.

```python
# Source: Pillow docs - https://pillow.readthedocs.io/
from PIL import Image, ImageSequence
from pathlib import Path
import io

def extract_gif_keyframes(gif_path: Path, max_frames: int = 5) -> list[bytes]:
    """Extract key frames from animated GIF.

    Args:
        gif_path: Path to GIF file
        max_frames: Maximum frames to extract

    Returns:
        List of frame images as PNG bytes
    """
    with Image.open(gif_path) as img:
        frames = list(ImageSequence.Iterator(img))
        n_frames = len(frames)

        if n_frames <= max_frames:
            # Take all frames
            indices = list(range(n_frames))
        else:
            # Sample evenly across animation
            step = n_frames // max_frames
            indices = [i * step for i in range(max_frames)]

        keyframes = []
        for i, frame in enumerate(frames):
            if i in indices:
                # Convert to RGB and save as PNG bytes
                frame_copy = frame.copy().convert("RGB")
                buf = io.BytesIO()
                frame_copy.save(buf, format="PNG")
                keyframes.append(buf.getvalue())

        return keyframes

def is_animated_gif(image_path: Path) -> bool:
    """Check if image is an animated GIF."""
    try:
        with Image.open(image_path) as img:
            return getattr(img, "is_animated", False)
    except Exception:
        return False
```

### Pattern 7: RAW Image Conversion

**What:** Convert camera RAW formats to RGB for vision model.
**When to use:** Processing CR2, NEF, ARW, and other RAW formats.

```python
# Source: rawpy docs - https://github.com/letmaik/rawpy
import rawpy
from PIL import Image
from pathlib import Path
import io

def convert_raw_to_jpeg(raw_path: Path) -> bytes:
    """Convert camera RAW file to JPEG bytes.

    Args:
        raw_path: Path to RAW file (CR2, NEF, ARW, etc.)

    Returns:
        JPEG image bytes
    """
    with rawpy.imread(str(raw_path)) as raw:
        rgb = raw.postprocess()

    # Convert numpy array to PIL Image
    img = Image.fromarray(rgb)

    # Save as JPEG bytes
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()
```

### Pattern 8: HEIC Format Handling

**What:** Register HEIC support with Pillow.
**When to use:** Module initialization for media processing.

```python
# Source: pillow-heif docs - https://github.com/bigcat88/pillow_heif
from PIL import Image
from pillow_heif import register_heif_opener

# Register HEIC support globally (do this once at module load)
register_heif_opener()

def open_heic(heic_path: Path) -> Image.Image:
    """Open HEIC file as PIL Image.

    After registering the opener, HEIC files work like any other format.
    """
    return Image.open(heic_path)
```

### Anti-Patterns to Avoid

- **Frame sampling for videos:** User decision is audio-first approach; don't use frame sampling as primary strategy
- **Cloud transcription APIs:** User decided on local Whisper; don't use OpenAI Whisper API
- **Separate media command:** Integrate with existing `gsift process` command, not a separate command
- **New summary table for media:** Store descriptions in existing `summary` field on File model
- **Hardcoding vision model:** Use VisionConfig like LLMConfig for provider flexibility

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Image format detection | MIME sniffing code | Pillow + plugins | Handles edge cases, ICC profiles |
| Audio transcription | Custom ASR model | Whisper | State-of-art accuracy, local, MIT license |
| Vision API calls | Direct provider SDK | LiteLLM | Already in project, provider-agnostic |
| Video audio extraction | ffmpeg subprocess calls | MoviePy | Cleaner API, handles temp files |
| HEIC decoding | libheif bindings | pillow-heif | Drop-in Pillow plugin |
| RAW conversion | dcraw subprocess | rawpy | Python-native, returns numpy array |
| Silence detection | Custom amplitude analysis | pydub | Well-tested, handles audio formats |

**Key insight:** Media processing has many format-specific edge cases. Use established libraries that handle codec variations, corrupt files, and unusual encodings.

## Common Pitfalls

### Pitfall 1: Whisper Model Download Blocks First Run

**What goes wrong:** First transcription call blocks while downloading model (100MB - 3GB depending on size).
**Why it happens:** Whisper downloads models on first load_model() call.
**How to avoid:**
- Use smaller model (base: 74M) as default
- Document that first run downloads model
- Consider lazy loading in EmbeddingService pattern
**Warning signs:** Long delay on first video processing.

### Pitfall 2: Memory Exhaustion with Large Videos

**What goes wrong:** OOM when loading large video files.
**Why it happens:** MoviePy loads frames into memory; long videos can be gigabytes.
**How to avoid:**
- Extract audio only (don't load video frames)
- Set max_video_duration config limit
- Process in chunks for very long videos
**Warning signs:** Video files over 1GB, process killed.

### Pitfall 3: HEIC Plugin Not Registered

**What goes wrong:** "cannot identify image file" error for HEIC files.
**Why it happens:** pillow-heif must register its opener before Image.open().
**How to avoid:** Call `register_heif_opener()` at module import time.
**Warning signs:** Apple photos failing, works for other formats.

### Pitfall 4: Vision Model Without Vision Support

**What goes wrong:** "Model does not support vision" error.
**Why it happens:** User configures text-only model in VisionConfig.
**How to avoid:**
- Use `litellm.supports_vision(model)` to validate before processing
- Provide sensible default (Claude, GPT-4V, Gemini)
**Warning signs:** LiteLLM errors about image content type.

### Pitfall 5: Video Without Audio Track

**What goes wrong:** Exception when extracting audio from silent video.
**Why it happens:** Some videos (screen recordings, animations) have no audio track.
**How to avoid:**
- Check `video.audio is not None` before extraction
- Provide fallback description strategy (frame description or metadata-only)
**Warning signs:** "Video has no audio track" errors.

### Pitfall 6: ffmpeg Not Installed

**What goes wrong:** "ffmpeg not found" or subprocess errors.
**Why it happens:** Whisper and MoviePy require system ffmpeg installation.
**How to avoid:**
- Document ffmpeg as system dependency
- Add ffmpeg check to `gsift doctor` command
- Clear error message with installation instructions
**Warning signs:** Errors on fresh install, works after apt/brew install.

### Pitfall 7: RAW Format Not Supported

**What goes wrong:** rawpy fails on certain camera RAW formats.
**Why it happens:** LibRaw doesn't support some very new or obscure cameras.
**How to avoid:**
- Catch rawpy errors and mark as unsupported
- Try thumbnail extraction as fallback (many RAW files embed JPEG preview)
**Warning signs:** Errors on specific camera models only.

### Pitfall 8: Base64 Image Too Large for Vision API

**What goes wrong:** API error or timeout on large images.
**Why it happens:** Some vision APIs have image size limits (e.g., 20MB).
**How to avoid:**
- Resize large images before encoding (max 2048px on long edge)
- Compress to JPEG with reasonable quality
**Warning signs:** Timeout on large images, works on small.

## Code Examples

### Complete MediaExtractor Class

```python
# src/gsift/extraction/media.py
"""Media file extraction (images and videos)."""

import base64
import io
import logging
import tempfile
from pathlib import Path
from typing import Optional

import litellm
from PIL import Image, ImageSequence
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from gsift.extraction.base import ExtractionResult
from gsift.core.config import VisionConfig

logger = logging.getLogger(__name__)

# Register HEIC support at module load
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    logger.debug("pillow-heif not installed, HEIC support disabled")

# MIME types this extractor handles
IMAGE_MIME_TYPES = {
    "image/jpeg", "image/png", "image/gif", "image/webp",
    "image/heic", "image/heif", "image/tiff",
    "image/x-canon-cr2", "image/x-nikon-nef", "image/x-sony-arw",
    "image/bmp",
}

VIDEO_MIME_TYPES = {
    "video/mp4", "video/quicktime", "video/x-msvideo",
    "video/webm", "video/mpeg",
}

# Retryable LiteLLM errors
RETRYABLE_ERRORS = (
    litellm.RateLimitError,
    litellm.ServiceUnavailableError,
    litellm.APIConnectionError,
)


class MediaExtractor:
    """Extract descriptions from images and transcriptions from videos."""

    def __init__(
        self,
        drive_service,
        vision_config: VisionConfig,
        whisper_model: str = "base",
        max_video_duration: int = 3600,
    ):
        """Initialize media extractor.

        Args:
            drive_service: DriveService for downloading files
            vision_config: Vision model configuration
            whisper_model: Whisper model size
            max_video_duration: Max video length in seconds
        """
        self._drive = drive_service.service
        self._vision_config = vision_config
        self._whisper_model_name = whisper_model
        self._max_video_duration = max_video_duration
        self._whisper_model = None  # Lazy load

    def can_extract(self, mime_type: str) -> bool:
        """Check if this extractor handles the MIME type."""
        if not self._vision_config.enabled:
            return False
        return mime_type in IMAGE_MIME_TYPES or mime_type in VIDEO_MIME_TYPES

    def extract(
        self,
        file_id: str,
        mime_type: str,
        filename: str = "",
        folder_path: str = "",
    ) -> ExtractionResult:
        """Extract content from a media file.

        For images: generates description via vision model
        For videos: transcribes audio via Whisper
        """
        try:
            if mime_type in IMAGE_MIME_TYPES:
                content = self._extract_image(file_id, mime_type, filename, folder_path)
            elif mime_type in VIDEO_MIME_TYPES:
                content = self._extract_video(file_id, mime_type, filename, folder_path)
            else:
                return ExtractionResult(
                    file_id=file_id,
                    content="",
                    success=False,
                    error=f"Unsupported MIME type: {mime_type}",
                    mime_type=mime_type,
                )

            return ExtractionResult(
                file_id=file_id,
                content=content,
                success=True,
                mime_type=mime_type,
            )
        except Exception as e:
            logger.warning(f"Media extraction failed for {file_id}: {e}")
            return ExtractionResult(
                file_id=file_id,
                content="",
                success=False,
                error=str(e),
                mime_type=mime_type,
            )

    def _extract_image(
        self,
        file_id: str,
        mime_type: str,
        filename: str,
        folder_path: str,
    ) -> str:
        """Extract description from image."""
        # Download image
        with tempfile.NamedTemporaryFile(suffix=self._get_extension(mime_type)) as tmp:
            content = self._drive.files().get_media(fileId=file_id).execute()
            tmp.write(content)
            tmp.flush()
            tmp_path = Path(tmp.name)

            # Handle special formats
            image_bytes = self._prepare_image(tmp_path, mime_type)

            # Check for animated GIF
            is_animated = mime_type == "image/gif" and self._is_animated(tmp_path)

            if is_animated:
                return self._describe_animated_gif(tmp_path, filename, folder_path)
            else:
                return self._describe_image(image_bytes, mime_type, filename, folder_path)

    def _prepare_image(self, image_path: Path, mime_type: str) -> bytes:
        """Prepare image for vision API (convert if needed, resize if large)."""
        # Handle RAW formats
        if mime_type in {"image/x-canon-cr2", "image/x-nikon-nef", "image/x-sony-arw"}:
            return self._convert_raw(image_path)

        # Read image and resize if too large
        with Image.open(image_path) as img:
            # Convert to RGB if needed
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGB")

            # Resize if too large (max 2048px on long edge)
            max_size = 2048
            if max(img.size) > max_size:
                ratio = max_size / max(img.size)
                new_size = (int(img.size[0] * ratio), int(img.size[1] * ratio))
                img = img.resize(new_size, Image.Resampling.LANCZOS)

            # Save as JPEG
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=85)
            return buf.getvalue()

    def _convert_raw(self, raw_path: Path) -> bytes:
        """Convert camera RAW to JPEG."""
        try:
            import rawpy
            with rawpy.imread(str(raw_path)) as raw:
                rgb = raw.postprocess()
            img = Image.fromarray(rgb)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=85)
            return buf.getvalue()
        except ImportError:
            raise ValueError("rawpy not installed - cannot process RAW files")

    def _is_animated(self, image_path: Path) -> bool:
        """Check if image is animated."""
        try:
            with Image.open(image_path) as img:
                return getattr(img, "is_animated", False)
        except Exception:
            return False

    @retry(
        retry=retry_if_exception_type(RETRYABLE_ERRORS),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=60),
    )
    def _describe_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        filename: str,
        folder_path: str,
    ) -> str:
        """Call vision model to describe image."""
        # Check vision support
        if not litellm.supports_vision(model=self._vision_config.model):
            raise ValueError(f"Model {self._vision_config.model} does not support vision")

        image_b64 = base64.b64encode(image_bytes).decode("utf-8")

        prompt = f"""Describe this image comprehensively for search indexing.

Context:
- Filename: {filename}
- Location: {folder_path}

Include in your description:
1. Main subject and objects visible
2. Any text visible in the image (OCR) - critical for screenshots and documents
3. Scene context, colors, and layout
4. For document-like images: prioritize extracting all visible text
5. Describe people generically (e.g., "a woman presenting")
6. Note any quality issues (blurry, dark) if relevant

For screenshots or document scans, focus primarily on transcribing all visible text.

Provide a detailed 1-2 paragraph description."""

        response = litellm.completion(
            model=self._vision_config.model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{image_b64}",
                            }
                        }
                    ]
                }
            ],
            max_tokens=self._vision_config.max_tokens,
            temperature=self._vision_config.temperature,
        )

        return response.choices[0].message.content

    def _describe_animated_gif(
        self,
        gif_path: Path,
        filename: str,
        folder_path: str,
    ) -> str:
        """Describe animated GIF by sampling key frames."""
        keyframes = self._extract_keyframes(gif_path)

        # Describe first and last frame for context
        first_desc = self._describe_image(
            keyframes[0], "image/jpeg", filename, folder_path
        )

        if len(keyframes) > 1:
            last_desc = self._describe_image(
                keyframes[-1], "image/jpeg", filename, folder_path
            )
            return f"[Animated GIF - {len(keyframes)} key frames]\n\nFirst frame: {first_desc}\n\nLast frame: {last_desc}"
        else:
            return f"[Animated GIF]\n\n{first_desc}"

    def _extract_keyframes(self, gif_path: Path, max_frames: int = 3) -> list[bytes]:
        """Extract key frames from animated GIF."""
        with Image.open(gif_path) as img:
            frames = list(ImageSequence.Iterator(img))
            n_frames = len(frames)

            if n_frames <= max_frames:
                indices = list(range(n_frames))
            else:
                step = n_frames // max_frames
                indices = [i * step for i in range(max_frames)]

            keyframes = []
            for i, frame in enumerate(frames):
                if i in indices:
                    frame_rgb = frame.copy().convert("RGB")
                    buf = io.BytesIO()
                    frame_rgb.save(buf, format="JPEG", quality=85)
                    keyframes.append(buf.getvalue())

            return keyframes

    def _extract_video(
        self,
        file_id: str,
        mime_type: str,
        filename: str,
        folder_path: str,
    ) -> str:
        """Extract transcription from video."""
        from moviepy import VideoFileClip

        # Download video
        with tempfile.NamedTemporaryFile(suffix=self._get_extension(mime_type), delete=False) as tmp:
            content = self._drive.files().get_media(fileId=file_id).execute()
            tmp.write(content)
            tmp.flush()
            video_path = Path(tmp.name)

        try:
            # Check video duration
            with VideoFileClip(str(video_path)) as video:
                if video.duration > self._max_video_duration:
                    return f"[Video too long: {video.duration:.0f}s > {self._max_video_duration}s limit]"

                if video.audio is None:
                    return self._handle_silent_video(video_path, filename, folder_path)

                # Extract audio
                audio_path = Path(tempfile.mktemp(suffix=".wav"))
                video.audio.write_audiofile(
                    str(audio_path),
                    codec="pcm_s16le",
                    fps=16000,
                    verbose=False,
                    logger=None,
                )

            # Check for speech
            if not self._has_speech(audio_path):
                audio_path.unlink()
                return self._handle_silent_video(video_path, filename, folder_path)

            # Transcribe
            transcription = self._transcribe_audio(audio_path)
            audio_path.unlink()

            return transcription

        finally:
            video_path.unlink()

    def _handle_silent_video(
        self,
        video_path: Path,
        filename: str,
        folder_path: str,
    ) -> str:
        """Handle video without speech - return metadata description."""
        return f"[Silent video: {filename}]\nLocation: {folder_path}\nNo audio transcription available."

    def _has_speech(self, audio_path: Path) -> bool:
        """Check if audio has speech content."""
        try:
            from pydub import AudioSegment
            from pydub.silence import detect_nonsilent

            audio = AudioSegment.from_file(str(audio_path))
            nonsilent = detect_nonsilent(audio, min_silence_len=1000, silence_thresh=-40)

            if not nonsilent:
                return False

            total_nonsilent = sum(end - start for start, end in nonsilent)
            return total_nonsilent > len(audio) * 0.1

        except ImportError:
            # pydub not installed, assume has speech
            return True

    def _transcribe_audio(self, audio_path: Path) -> str:
        """Transcribe audio with Whisper."""
        import whisper

        if self._whisper_model is None:
            logger.info(f"Loading Whisper model: {self._whisper_model_name}")
            self._whisper_model = whisper.load_model(self._whisper_model_name)

        result = self._whisper_model.transcribe(str(audio_path))

        # Format with timestamps
        segments = []
        for seg in result.get("segments", []):
            start = self._format_time(seg["start"])
            end = self._format_time(seg["end"])
            text = seg["text"].strip()
            segments.append(f"[{start} -> {end}] {text}")

        return "\n".join(segments) if segments else result.get("text", "")

    @staticmethod
    def _format_time(seconds: float) -> str:
        """Format seconds as timestamp."""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{secs:02d}"
        return f"{minutes:02d}:{secs:02d}"

    @staticmethod
    def _get_extension(mime_type: str) -> str:
        """Get file extension for MIME type."""
        ext_map = {
            "image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif",
            "image/webp": ".webp", "image/heic": ".heic", "image/heif": ".heif",
            "image/tiff": ".tiff", "image/bmp": ".bmp",
            "image/x-canon-cr2": ".cr2", "image/x-nikon-nef": ".nef",
            "image/x-sony-arw": ".arw",
            "video/mp4": ".mp4", "video/quicktime": ".mov",
            "video/x-msvideo": ".avi", "video/webm": ".webm",
        }
        return ext_map.get(mime_type, "")
```

### VisionConfig Addition to config.py

```python
# Addition to src/gsift/core/config.py

class VisionConfig(BaseModel):
    """Vision model configuration for image descriptions."""

    model: str = Field(
        default="claude-sonnet-4-20250514",
        description="LiteLLM model identifier with vision support",
    )
    max_tokens: int = Field(
        default=500,
        description="Max tokens for image description",
    )
    temperature: float = Field(
        default=0.3,
        description="Lower temp for consistent descriptions",
    )


class MediaConfig(BaseModel):
    """Media processing configuration."""

    enabled: bool = Field(
        default=True,
        description="Enable/disable media processing entirely",
    )
    vision: VisionConfig = Field(
        default_factory=VisionConfig,
        description="Vision model settings for images",
    )
    whisper_model: str = Field(
        default="base",
        description="Whisper model size: tiny, base, small, medium, large, turbo",
    )
    max_video_duration: int = Field(
        default=3600,
        description="Max video duration in seconds",
    )


class ProfileConfig(BaseModel):
    """Configuration for a single profile."""

    # ... existing fields ...
    media: MediaConfig = Field(
        default_factory=MediaConfig,
        description="Media processing configuration",
    )
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Cloud vision APIs | Local+cloud via LiteLLM | 2024+ | Provider flexibility, same interface |
| OpenAI Whisper API | Local openai-whisper | 2023+ | Free, no rate limits, full control |
| Frame sampling for video | Audio transcription first | Best practice | Better accuracy for spoken content |
| Custom HEIC decoder | pillow-heif plugin | 2024+ | Drop-in Pillow support |
| Tesseract for image OCR | Vision model OCR | 2024+ | Better accuracy, understands context |

**Deprecated/outdated:**
- Separate vision SDK per provider: Use LiteLLM for unified interface
- Manual ffmpeg subprocess for audio: Use MoviePy for cleaner API
- PIL for HEIC: Requires pillow-heif plugin

## Open Questions

1. **Whisper Model Size Default**
   - What we know: base (74M) is good balance, turbo is fastest large model
   - What's unclear: Optimal default for drive content (meetings, tutorials, etc.)
   - Recommendation: Default to `base`, document options for users

2. **Very Large File Handling**
   - What we know: User wants large files processed, not excluded
   - What's unclear: How to handle multi-GB videos within memory
   - Recommendation: Stream audio extraction, chunk long videos at 30-min boundaries

3. **Silent Video Fallback**
   - What we know: User deferred this to Claude's discretion
   - What's unclear: Frame sampling vs metadata-only for silent videos
   - Recommendation: Return metadata-only description; frame sampling adds complexity with minimal value

4. **Screenshot Detection**
   - What we know: OCR should be prioritized for screenshots
   - What's unclear: How to detect screenshots vs photos
   - Recommendation: Include OCR instruction in all image prompts; vision model handles appropriately

## Sources

### Primary (HIGH confidence)
- [LiteLLM Vision Docs](https://docs.litellm.ai/docs/completion/vision) - Vision API usage, base64 encoding
- [OpenAI Whisper GitHub](https://github.com/openai/whisper) - Model sizes, transcribe API, MIT license
- [Pillow Documentation](https://pillow.readthedocs.io/en/stable/) - Image format support, ImageSequence
- [pillow-heif PyPI](https://pypi.org/project/pillow-heif/) - v1.2.0, HEIC/HEIF support
- [rawpy GitHub](https://github.com/letmaik/rawpy) - Camera RAW format handling
- [MoviePy PyPI](https://pypi.org/project/moviepy/) - v2.0, audio extraction
- [pydub GitHub](https://github.com/jiaaro/pydub) - Silence detection

### Secondary (MEDIUM confidence)
- [faster-whisper GitHub](https://github.com/SYSTRAN/faster-whisper) - 4x speed improvement
- [whisper-timestamped GitHub](https://github.com/linto-ai/whisper-timestamped) - Word-level timestamps
- [Modal Blog: Whisper Variants](https://modal.com/blog/choosing-whisper-variants) - Performance comparison

### Tertiary (LOW confidence)
- Community discussions on optimal Whisper model sizes
- Blog posts on video transcription best practices

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - Official docs, PyPI verified, libraries in active use
- Architecture: HIGH - Follows existing project patterns (LLMConfig, Extractor Protocol)
- Pitfalls: MEDIUM - Mix of official docs and community experience
- Vision API usage: HIGH - LiteLLM docs verified
- Whisper usage: HIGH - OpenAI GitHub verified

**Research date:** 2026-02-03
**Valid until:** 2026-03-03 (30 days - libraries are stable)
