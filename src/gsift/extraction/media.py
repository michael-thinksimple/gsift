"""Media file extraction (images and videos).

This module provides MediaExtractor for extracting searchable content from media files:
- Images: Description via vision model (LiteLLM)
- Videos: Transcription via local Whisper model

Alt-text and context handling:
- Filename and folder path provide context for descriptions
- OCR is prioritized for screenshots and document-like images
- Animated GIFs get keyframe descriptions
- Videos get timestamped transcriptions

IMPORTANT: For videos, this uses the audio-first approach per user decision.
Frame sampling is NOT used as the primary strategy.
"""

import base64
import io
import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

import litellm
from PIL import Image, ImageSequence
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from gsift.extraction.base import ExtractionResult
from gsift.core.config import MediaConfig, VisionConfig

logger = logging.getLogger(__name__)


def _truncate_error(error: Exception, max_length: int = 200) -> str:
    """Truncate verbose error messages for cleaner logging.

    MoviePy/ffmpeg errors can include entire ffprobe output (100+ lines).
    Extract just the meaningful error portion.

    Args:
        error: The exception to format
        max_length: Maximum length for the error message

    Returns:
        Truncated error string
    """
    msg = str(error)

    # For ffmpeg errors, extract just the error line
    if "ffmpeg" in msg.lower() or "Input #0" in msg:
        lines = msg.split("\n")
        # Look for actual error lines (scan from end, errors usually at bottom)
        for line in reversed(lines):
            line = line.strip()
            if not line:
                continue
            # Skip metadata/stream info lines
            if line.startswith(("Input #", "Stream #", "Metadata:",
                               "Duration:", "Side data:", "major_brand",
                               "minor_version", "compatible_brands",
                               "creation_time", "com.apple", "handler_name",
                               "vendor_id", "encoder", "DOVI", "displaymatrix",
                               "Ambient")):
                continue
            # Found a meaningful error line
            if len(line) > 100:
                line = line[:100] + "..."
            return f"ffmpeg: {line}"
        # Fallback
        return "ffmpeg: failed to process video"

    # General truncation
    if len(msg) > max_length:
        return msg[:max_length] + "..."

    return msg


# Register HEIC support at module load
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
    logger.debug("HEIC support enabled via pillow-heif")
except ImportError:
    logger.debug("pillow-heif not installed, HEIC support disabled")

# MIME types this extractor handles
IMAGE_MIME_TYPES = frozenset({
    "image/jpeg",
    "image/png",
    "image/gif",
    "image/webp",
    "image/heic",
    "image/heif",
    "image/tiff",
    "image/x-canon-cr2",
    "image/x-nikon-nef",
    "image/x-sony-arw",
    "image/bmp",
})

VIDEO_MIME_TYPES = frozenset({
    "video/mp4",
    "video/quicktime",
    "video/x-msvideo",
    "video/webm",
    "video/mpeg",
})

# RAW camera formats requiring conversion
RAW_MIME_TYPES = frozenset({
    "image/x-canon-cr2",
    "image/x-nikon-nef",
    "image/x-sony-arw",
})

# Retryable LiteLLM errors
RETRYABLE_ERRORS = (
    litellm.RateLimitError,
    litellm.ServiceUnavailableError,
    litellm.APIConnectionError,
)

# MIME type to file extension mapping
_MIME_TO_EXT = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "image/heif": ".heif",
    "image/tiff": ".tiff",
    "image/bmp": ".bmp",
    "image/x-canon-cr2": ".cr2",
    "image/x-nikon-nef": ".nef",
    "image/x-sony-arw": ".arw",
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/x-msvideo": ".avi",
    "video/webm": ".webm",
    "video/mpeg": ".mpeg",
}

# Image description prompt - prioritizes OCR for screenshots/documents
IMAGE_PROMPT = """Describe this image comprehensively for search indexing.

Context:
- Filename: {filename}
- Location: {folder_path}

Include in your description:
1. Main subject and objects visible
2. Any text visible in the image (OCR) - this is critical for screenshots and documents
3. Scene context, colors, and layout
4. For document-like images: prioritize extracting all visible text
5. Describe people generically (e.g., "a woman presenting") without identification
6. Note any quality issues (blurry, dark) if relevant

For screenshots or document scans, focus primarily on transcribing all visible text.

Provide a detailed 1-2 paragraph description."""


class ClaudeCLIVisionDescriber:
    """Describe images using Claude Code CLI.

    Shells out to the `claude` command for each image, reusing
    the user's existing Claude Code authentication. This avoids
    needing API keys configured separately.

    Session Management:
    - Creates a single session for the entire batch using a known UUID
    - Subsequent images resume the session and use /clear to reset context
    - This avoids creating many individual sessions in the conversation history
    """

    def __init__(self, config: VisionConfig) -> None:
        """Initialize vision describer.

        Args:
            config: Vision configuration (max_tokens used for prompt guidance)
        """
        import uuid

        self._config = config
        self._session_id = str(uuid.uuid4())
        self._session_started = False

    @property
    def session_id(self) -> str:
        """Get the session ID used for this describer batch."""
        return self._session_id

    def describe(
        self,
        image_path: Path,
        filename: str,
        folder_path: str,
    ) -> str:
        """Generate a description for an image using Claude CLI.

        Args:
            image_path: Path to image file (JPEG format)
            filename: Original filename for context
            folder_path: Folder path for context

        Returns:
            Generated description text

        Raises:
            RuntimeError: If Claude CLI fails
        """
        prompt = IMAGE_PROMPT.format(filename=filename, folder_path=folder_path)

        # For subsequent calls, prefix with /clear to reset context
        if self._session_started:
            prompt = "/clear\n\n" + prompt

        # Write prompt to temp file to avoid shell escaping issues
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False
        ) as f:
            # Claude CLI supports image references with @path syntax
            f.write(f"{prompt}\n\nImage: @{image_path}")
            temp_path = f.name

        try:
            # Build command based on session state
            if self._session_started:
                # Resume existing session
                cmd = ["claude", "-r", self._session_id, "-p", f"@{temp_path}"]
            else:
                # Create new session with known ID
                cmd = ["claude", "--session-id", self._session_id, "-p", f"@{temp_path}"]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=120,  # 2 minute timeout per image
            )

            if result.returncode != 0:
                raise RuntimeError(f"Claude CLI failed: {result.stderr}")

            # Mark session as started after first successful call
            self._session_started = True

            return result.stdout.strip()
        finally:
            # Clean up temp file
            Path(temp_path).unlink(missing_ok=True)


class MediaExtractor:
    """Extract descriptions from images and transcriptions from videos.

    This extractor follows the Extractor Protocol pattern:
    - can_extract(mime_type) -> bool
    - extract(file_id, mime_type, filename, folder_path) -> ExtractionResult

    Images are described via LiteLLM vision API. Videos are transcribed via
    local Whisper model with timestamp formatting.

    Usage:
        extractor = MediaExtractor(drive_service, media_config)
        if extractor.can_extract("image/jpeg"):
            result = extractor.extract(file_id, "image/jpeg", "photo.jpg", "/photos")
    """

    def __init__(
        self,
        drive_service,
        media_config: MediaConfig,
    ) -> None:
        """Initialize media extractor.

        Args:
            drive_service: DriveService for downloading files from Google Drive
            media_config: Media processing configuration (vision, whisper, limits)
        """
        self._drive = drive_service.service
        self._media_config = media_config
        self._vision_config = media_config.vision
        self._whisper_model_name = media_config.whisper_model
        self._max_video_duration = media_config.max_video_duration
        self._whisper_model = None  # Lazy load

        # Initialize vision describer based on provider
        if self._vision_config.provider == "claude-cli":
            self._cli_describer = ClaudeCLIVisionDescriber(self._vision_config)
        else:
            self._cli_describer = None

    def can_extract(self, mime_type: str) -> bool:
        """Check if this extractor handles the given MIME type.

        Args:
            mime_type: The MIME type to check.

        Returns:
            True if this extractor can handle the MIME type and media
            processing is enabled.
        """
        if not self._media_config.enabled:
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

        Args:
            file_id: The Google Drive file ID.
            mime_type: The MIME type of the file.
            filename: Original filename (provides context).
            folder_path: Folder path (provides context).

        Returns:
            ExtractionResult with description/transcription or error.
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
            error_msg = _truncate_error(e)
            logger.warning(f"Media extraction failed for {file_id}: {error_msg}")
            return ExtractionResult(
                file_id=file_id,
                content="",
                success=False,
                error=error_msg,
                mime_type=mime_type,
            )

    def _extract_image(
        self,
        file_id: str,
        mime_type: str,
        filename: str,
        folder_path: str,
    ) -> str:
        """Extract description from image.

        Pipeline:
        1. Download image from Drive to temp file
        2. Prepare image (convert RAW if needed, resize if large)
        3. Check for animated GIF
        4. Generate description via vision model

        Args:
            file_id: Google Drive file ID
            mime_type: MIME type of the image
            filename: Original filename for context
            folder_path: Folder path for context

        Returns:
            Generated description text
        """
        ext = self._get_extension(mime_type)
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            content = self._drive.files().get_media(fileId=file_id).execute()
            tmp.write(content)
            tmp.flush()
            tmp_path = Path(tmp.name)

        try:
            # Check for animated GIF before preparing image
            is_animated = mime_type == "image/gif" and self._is_animated(tmp_path)

            if is_animated:
                return self._describe_animated_gif(tmp_path, filename, folder_path)

            # Prepare image (convert RAW, resize if needed)
            image_bytes = self._prepare_image(tmp_path, mime_type)
            return self._describe_image(image_bytes, filename, folder_path)
        finally:
            tmp_path.unlink()

    def _prepare_image(self, image_path: Path, mime_type: str) -> bytes:
        """Prepare image for vision API.

        Handles:
        - RAW format conversion (CR2, NEF, ARW) via rawpy
        - RGB mode conversion
        - Resizing large images (max 2048px on long edge)
        - JPEG encoding for API submission

        Args:
            image_path: Path to the image file
            mime_type: MIME type of the image

        Returns:
            JPEG-encoded bytes ready for base64 encoding

        Raises:
            ValueError: If RAW format but rawpy not installed
        """
        # Handle RAW formats
        if mime_type in RAW_MIME_TYPES:
            return self._convert_raw(image_path)

        # Open image and convert/resize as needed
        with Image.open(image_path) as img:
            # Convert to RGB if needed (handles RGBA, P, L, etc.)
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGB")
            elif img.mode == "RGBA":
                # Convert RGBA to RGB for JPEG
                background = Image.new("RGB", img.size, (255, 255, 255))
                background.paste(img, mask=img.split()[3])
                img = background

            # Resize if too large (max 2048px on long edge)
            max_size = 2048
            if max(img.size) > max_size:
                ratio = max_size / max(img.size)
                new_size = (int(img.size[0] * ratio), int(img.size[1] * ratio))
                img = img.resize(new_size, Image.Resampling.LANCZOS)
                logger.debug(f"Resized image from {img.size} to {new_size}")

            # Encode as JPEG
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=85)
            return buf.getvalue()

    def _convert_raw(self, raw_path: Path) -> bytes:
        """Convert camera RAW file to JPEG bytes.

        Args:
            raw_path: Path to RAW file (CR2, NEF, ARW, etc.)

        Returns:
            JPEG-encoded bytes

        Raises:
            ValueError: If rawpy is not installed
        """
        try:
            import rawpy
        except ImportError:
            raise ValueError(
                "rawpy not installed - cannot process RAW camera files. "
                "Install with: pip install rawpy"
            )

        with rawpy.imread(str(raw_path)) as raw:
            rgb = raw.postprocess()

        img = Image.fromarray(rgb)

        # Resize if too large
        max_size = 2048
        if max(img.size) > max_size:
            ratio = max_size / max(img.size)
            new_size = (int(img.size[0] * ratio), int(img.size[1] * ratio))
            img = img.resize(new_size, Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        return buf.getvalue()

    def _is_animated(self, image_path: Path) -> bool:
        """Check if image is animated (multi-frame).

        Args:
            image_path: Path to image file

        Returns:
            True if image has multiple frames (animated GIF)
        """
        try:
            with Image.open(image_path) as img:
                return getattr(img, "is_animated", False)
        except Exception:
            return False

    def _describe_image(
        self,
        image_bytes: bytes,
        filename: str,
        folder_path: str,
    ) -> str:
        """Call vision model to describe image.

        Dispatches to either LiteLLM API or Claude CLI based on
        vision.provider configuration.

        Args:
            image_bytes: JPEG-encoded image bytes
            filename: Original filename for context
            folder_path: Folder path for context

        Returns:
            Generated description text

        Raises:
            ValueError: If configured model doesn't support vision (litellm only)
            RuntimeError: If Claude CLI fails (claude-cli only)
        """
        if self._cli_describer is not None:
            return self._describe_image_cli(image_bytes, filename, folder_path)
        return self._describe_image_litellm(image_bytes, filename, folder_path)

    def _describe_image_cli(
        self,
        image_bytes: bytes,
        filename: str,
        folder_path: str,
    ) -> str:
        """Describe image using Claude CLI.

        Saves image to temp file and calls Claude CLI with @path syntax.

        Args:
            image_bytes: JPEG-encoded image bytes
            filename: Original filename for context
            folder_path: Folder path for context

        Returns:
            Generated description text
        """
        # Save image bytes to temp file for Claude CLI
        with tempfile.NamedTemporaryFile(
            suffix=".jpg", delete=False
        ) as tmp:
            tmp.write(image_bytes)
            tmp.flush()
            tmp_path = Path(tmp.name)

        try:
            return self._cli_describer.describe(tmp_path, filename, folder_path)
        finally:
            tmp_path.unlink(missing_ok=True)

    @retry(
        retry=retry_if_exception_type(RETRYABLE_ERRORS),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=60),
    )
    def _describe_image_litellm(
        self,
        image_bytes: bytes,
        filename: str,
        folder_path: str,
    ) -> str:
        """Call vision model via LiteLLM API.

        Uses LiteLLM for provider-agnostic vision API access. Includes
        retry logic for rate limits and transient errors.

        Args:
            image_bytes: JPEG-encoded image bytes
            filename: Original filename for context
            folder_path: Folder path for context

        Returns:
            Generated description text

        Raises:
            ValueError: If configured model doesn't support vision
            litellm.RateLimitError: If rate limited (retries first)
            litellm.APIConnectionError: If connection fails (retries first)
        """
        # Validate vision support
        if not litellm.supports_vision(model=self._vision_config.model):
            raise ValueError(
                f"Model {self._vision_config.model} does not support vision. "
                "Configure a vision-capable model in media.vision.model"
            )

        # Encode image as base64
        image_b64 = base64.b64encode(image_bytes).decode("utf-8")

        # Build context-aware prompt
        prompt = IMAGE_PROMPT.format(filename=filename, folder_path=folder_path)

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
                            },
                        },
                    ],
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
        """Describe animated GIF by sampling key frames.

        Per CONTEXT.md: Note it's animated + describe key frames (not just first frame).
        Samples 3 frames evenly across the animation and describes first and last.

        Args:
            gif_path: Path to GIF file
            filename: Original filename for context
            folder_path: Folder path for context

        Returns:
            Formatted description noting animation with frame descriptions
        """
        keyframes = self._extract_keyframes(gif_path)
        frame_count = self._get_frame_count(gif_path)

        # Describe first frame
        first_desc = self._describe_image(keyframes[0], filename, folder_path)

        if len(keyframes) > 1:
            # Describe last frame
            last_desc = self._describe_image(keyframes[-1], filename, folder_path)
            return (
                f"[Animated GIF - {frame_count} frames]\n\n"
                f"First frame: {first_desc}\n\n"
                f"Last frame: {last_desc}"
            )
        else:
            return f"[Animated GIF - {frame_count} frames]\n\n{first_desc}"

    def _extract_keyframes(self, gif_path: Path, max_frames: int = 3) -> list[bytes]:
        """Extract key frames from animated GIF.

        Samples frames evenly across the animation for representative coverage.

        Args:
            gif_path: Path to GIF file
            max_frames: Maximum number of frames to extract

        Returns:
            List of JPEG-encoded frame bytes
        """
        with Image.open(gif_path) as img:
            frames = list(ImageSequence.Iterator(img))
            n_frames = len(frames)

            if n_frames <= max_frames:
                indices = list(range(n_frames))
            else:
                # Sample evenly across animation
                step = n_frames // max_frames
                indices = [i * step for i in range(max_frames)]

            keyframes = []
            for i, frame in enumerate(frames):
                if i in indices:
                    # Convert to RGB and encode as JPEG
                    frame_rgb = frame.copy().convert("RGB")
                    buf = io.BytesIO()
                    frame_rgb.save(buf, format="JPEG", quality=85)
                    keyframes.append(buf.getvalue())

            return keyframes

    def _get_frame_count(self, gif_path: Path) -> int:
        """Get total frame count for animated GIF.

        Args:
            gif_path: Path to GIF file

        Returns:
            Number of frames in the animation
        """
        try:
            with Image.open(gif_path) as img:
                return getattr(img, "n_frames", 1)
        except Exception:
            return 1

    def _extract_video(
        self,
        file_id: str,
        mime_type: str,
        filename: str,
        folder_path: str,
    ) -> str:
        """Extract transcription from video.

        Uses audio-first approach per user decision:
        1. Download video to temp file
        2. Check duration against limit
        3. Extract audio track
        4. Check for speech content
        5. Transcribe via Whisper with timestamps

        Args:
            file_id: Google Drive file ID
            mime_type: MIME type of the video
            filename: Original filename for context
            folder_path: Folder path for context

        Returns:
            Timestamped transcription or metadata-only description for silent videos
        """
        # Import MoviePy lazily (heavy dependency)
        from moviepy import VideoFileClip

        # Download video
        ext = self._get_extension(mime_type)
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            content = self._drive.files().get_media(fileId=file_id).execute()
            tmp.write(content)
            tmp.flush()
            video_path = Path(tmp.name)

        audio_path: Optional[Path] = None
        try:
            # Check video duration and audio
            with VideoFileClip(str(video_path)) as video:
                if video.duration > self._max_video_duration:
                    return (
                        f"[Video exceeds duration limit: {video.duration:.0f}s > "
                        f"{self._max_video_duration}s]\n"
                        f"Filename: {filename}\n"
                        f"Location: {folder_path}"
                    )

                if video.audio is None or video.audio.duration is None or video.audio.duration <= 0:
                    return self._handle_silent_video(filename, folder_path)

                # Extract audio to temp WAV file (16kHz for Whisper)
                audio_path = Path(tempfile.mktemp(suffix=".wav"))
                video.audio.write_audiofile(
                    str(audio_path),
                    codec="pcm_s16le",
                    fps=16000,
                    logger=None,
                )

            # Check for actual speech content
            if not self._has_speech(audio_path):
                return self._handle_silent_video(filename, folder_path)

            # Transcribe audio
            return self._transcribe_audio(audio_path)

        finally:
            # Clean up temp files
            video_path.unlink(missing_ok=True)
            if audio_path and audio_path.exists():
                audio_path.unlink(missing_ok=True)

    def _handle_silent_video(self, filename: str, folder_path: str) -> str:
        """Handle video without speech - return metadata description.

        Per CONTEXT.md: Claude's discretion chose metadata-only over frame sampling
        for silent videos. Frame sampling adds complexity with minimal search value.

        Args:
            filename: Original filename
            folder_path: Folder path

        Returns:
            Metadata-only description
        """
        return (
            f"[Silent video: {filename}]\n"
            f"Location: {folder_path}\n"
            f"No audio transcription available."
        )

    def _has_speech(self, audio_path: Path) -> bool:
        """Check if audio has speech content (not just silence).

        Uses pydub for silence detection if available. If pydub is not
        installed, assumes audio has speech (conservative approach).

        Args:
            audio_path: Path to audio file

        Returns:
            True if audio contains non-silent content
        """
        try:
            from pydub import AudioSegment
            from pydub.silence import detect_nonsilent

            audio = AudioSegment.from_file(str(audio_path))
            nonsilent = detect_nonsilent(
                audio,
                min_silence_len=1000,  # 1 second
                silence_thresh=-40,  # dB threshold
            )

            if not nonsilent:
                return False

            # Consider it has speech if > 10% is non-silent
            total_nonsilent = sum(end - start for start, end in nonsilent)
            return total_nonsilent > len(audio) * 0.1

        except ImportError:
            # pydub not installed, assume has speech
            logger.debug("pydub not installed, assuming audio has speech")
            return True

    def _transcribe_audio(self, audio_path: Path) -> str:
        """Transcribe audio with faster-whisper.

        Uses lazy model loading - first call downloads the model.
        Returns formatted transcription with segment timestamps.

        Args:
            audio_path: Path to audio file

        Returns:
            Formatted transcription with timestamps per segment
        """
        from faster_whisper import WhisperModel

        # Lazy load Whisper model
        if self._whisper_model is None:
            logger.info(f"Loading Whisper model: {self._whisper_model_name}")
            self._whisper_model = WhisperModel(self._whisper_model_name)

        segments_iter, _info = self._whisper_model.transcribe(str(audio_path))

        # Format with timestamps
        segments = []
        for seg in segments_iter:
            start = self._format_time(seg.start)
            end = self._format_time(seg.end)
            text = seg.text.strip()
            segments.append(f"[{start} -> {end}] {text}")

        # Return formatted segments or empty string if no speech detected
        return "\n".join(segments) if segments else ""

    @staticmethod
    def _format_time(seconds: float) -> str:
        """Format seconds as timestamp (MM:SS or HH:MM:SS).

        Args:
            seconds: Time in seconds

        Returns:
            Formatted timestamp string
        """
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{secs:02d}"
        return f"{minutes:02d}:{secs:02d}"

    @staticmethod
    def _get_extension(mime_type: str) -> str:
        """Get file extension for MIME type.

        Args:
            mime_type: MIME type string

        Returns:
            File extension including dot (e.g., ".jpg")
        """
        return _MIME_TO_EXT.get(mime_type, "")
