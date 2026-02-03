---
phase: 07-media-processing
plan: 02
subsystem: extraction
tags: [litellm, whisper, pillow, vision-api, media-extraction, animated-gif]

# Dependency graph
requires:
  - phase: 07-01
    provides: MediaConfig, VisionConfig, media processing dependencies
  - phase: 03-01
    provides: ExtractionResult, Extractor Protocol pattern
provides:
  - MediaExtractor class for image descriptions and video transcriptions
  - IMAGE_MIME_TYPES and VIDEO_MIME_TYPES sets
  - Animated GIF keyframe description support
  - RAW camera format conversion support
affects: [07-03, 07-04]

# Tech tracking
tech-stack:
  added: []
  patterns: [LiteLLM vision API, Whisper lazy loading, tenacity retry decorator]

key-files:
  created:
    - src/gsift/extraction/media.py
  modified:
    - src/gsift/extraction/__init__.py

key-decisions:
  - "Images described via LiteLLM vision API with context-aware prompts"
  - "Videos transcribed via local Whisper with timestamp formatting"
  - "Animated GIFs: describe first and last keyframes"
  - "Silent videos: metadata-only description (no frame sampling)"
  - "RAW formats: graceful error if rawpy not installed"
  - "Large images: resize to max 2048px before vision API"

patterns-established:
  - "MediaExtractor follows Extractor Protocol (can_extract + extract)"
  - "Lazy model loading for Whisper (first use downloads model)"
  - "HEIC registration at module import time"

# Metrics
duration: 3min
completed: 2026-02-03
---

# Phase 7 Plan 2: MediaExtractor Implementation Summary

**MediaExtractor class with LiteLLM vision for images and local Whisper for video transcription**

## Performance

- **Duration:** 3 min
- **Started:** 2026-02-03T04:47:30Z
- **Completed:** 2026-02-03T04:50:37Z
- **Tasks:** 3 (2 committed - Task 2 content merged into Task 1 for code coherence)
- **Files created:** 1
- **Files modified:** 1

## Accomplishments

- MediaExtractor class following Extractor Protocol pattern
- Image description via LiteLLM vision API with context-aware prompts (filename, folder path)
- OCR priority in prompts for screenshots and document-like images
- RAW camera format conversion (CR2, NEF, ARW) via rawpy with graceful error handling
- Large image resizing (max 2048px on long edge) before vision API
- Animated GIF detection with keyframe description (first + last frames)
- HEIC/HEIF support registration at module load via pillow-heif
- Video transcription via local Whisper with timestamp formatting
- Silent video detection via pydub silence analysis
- Metadata-only description for silent videos
- Retry decorator for LiteLLM rate limits and transient errors

## Task Commits

Each task was committed atomically:

1. **Task 1: Create MediaExtractor with image description** - `9beffcb` (feat)
   - Created media.py with complete MediaExtractor implementation
   - Includes image extraction, video extraction, and all helper methods
2. **Task 3: Export MediaExtractor from extraction package** - `daccab0` (feat)

Note: Task 2 (video transcription) was implemented alongside Task 1 in the same file for code coherence. The video extraction methods (_extract_video, _has_speech, _handle_silent_video, _transcribe_audio, _format_time) are all included in the initial creation.

## Files Created/Modified

- `src/gsift/extraction/media.py` - New file (700 lines) with MediaExtractor class
- `src/gsift/extraction/__init__.py` - Added MediaExtractor, IMAGE_MIME_TYPES, VIDEO_MIME_TYPES exports

## Implementation Details

### Image Extraction Pipeline

1. Download image from Drive to temp file
2. Check for animated GIF (handle separately)
3. Prepare image: convert RAW formats, resize if > 2048px, encode as JPEG
4. Build context-aware prompt with filename and folder path
5. Call LiteLLM vision API with retry decorator
6. Return description text

### Video Extraction Pipeline

1. Download video to temp file
2. Check duration against max_video_duration limit
3. Check for audio track (no audio = silent video)
4. Extract audio to 16kHz WAV for Whisper
5. Check for speech content via pydub silence detection
6. Transcribe via lazy-loaded Whisper model
7. Format segments with timestamps [MM:SS -> MM:SS]

### MIME Types Supported

**Images (11 types):**
- Standard: JPEG, PNG, GIF, WebP, BMP, TIFF
- Apple: HEIC, HEIF
- Camera RAW: Canon CR2, Nikon NEF, Sony ARW

**Videos (5 types):**
- MP4, QuickTime (MOV), AVI, WebM, MPEG

## Decisions Made

- Context-aware prompts include filename and folder path for better descriptions
- OCR prioritized in prompts per CONTEXT.md (screenshots, documents)
- Animated GIFs get first + last frame descriptions (not all frames)
- Silent videos get metadata-only description per CONTEXT.md discretion decision
- RAW format support is optional (graceful error if rawpy not installed)
- Whisper model loads lazily on first transcription (avoids startup delay)
- Images resize to max 2048px to stay within vision API limits

## Deviations from Plan

**[Rule 3 - Blocking] Tasks 1 and 2 combined into single commit**

- **Issue:** Creating video extraction separately would duplicate file structure
- **Resolution:** Implemented complete MediaExtractor in Task 1 including video methods
- **Impact:** Task 2 commit skipped (no changes to commit), Task 3 proceeded normally

## Issues Encountered

None - implementation proceeded smoothly following research patterns from 07-RESEARCH.md.

## User Setup Required

None for image processing. For video transcription:
- ffmpeg must be installed (system dependency for Whisper/MoviePy)
- First video transcription will download Whisper model (~74MB for base)

## Next Phase Readiness

- MediaExtractor ready for integration in process command (07-03)
- Can be tested in isolation with Drive service mock
- All MIME types defined for routing in process pipeline

---
*Phase: 07-media-processing*
*Plan: 02*
*Completed: 2026-02-03*
