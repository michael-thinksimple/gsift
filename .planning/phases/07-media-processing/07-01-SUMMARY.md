---
phase: 07-media-processing
plan: 01
subsystem: config
tags: [whisper, pillow, moviepy, vision-api, ffmpeg, pydantic]

# Dependency graph
requires:
  - phase: 04-embeddings
    provides: EmbeddingConfig pattern for Pydantic models
  - phase: 06-cli-output
    provides: HealthCheck pattern for doctor command
provides:
  - VisionConfig model for image description settings
  - MediaConfig model for media processing settings
  - Media processing dependencies (whisper, pillow, moviepy, pydub)
  - ffmpeg health check in doctor command
affects: [07-02, 07-03, 07-04]

# Tech tracking
tech-stack:
  added: [openai-whisper, pillow, pillow-heif, moviepy, pydub, rawpy]
  patterns: [Pydantic nested config models, subprocess health checks]

key-files:
  created: []
  modified:
    - src/gsift/core/config.py
    - pyproject.toml
    - src/gsift/cli/main.py

key-decisions:
  - "VisionConfig follows LLMConfig pattern with model, max_tokens, temperature"
  - "MediaConfig has enabled toggle for easy disable"
  - "Whisper base model as default (balance of speed vs quality)"
  - "ffmpeg check as warning not failure (graceful degradation)"

patterns-established:
  - "Nested config models: MediaConfig contains VisionConfig"
  - "Optional dependency groups in pyproject.toml for heavy/optional features"
  - "Subprocess health checks with timeout in doctor command"

# Metrics
duration: 4min
completed: 2026-02-03
---

# Phase 7 Plan 1: Configuration and Dependencies Summary

**VisionConfig and MediaConfig Pydantic models with Whisper/Pillow/MoviePy dependencies and ffmpeg health check**

## Performance

- **Duration:** 4 min
- **Started:** 2026-02-03T04:42:55Z
- **Completed:** 2026-02-03T04:47:00Z
- **Tasks:** 3
- **Files modified:** 3

## Accomplishments

- VisionConfig model with vision-capable LLM settings (model, max_tokens, temperature)
- MediaConfig model with enabled toggle, VisionConfig, whisper_model, max_video_duration
- ProfileConfig.media field with MediaConfig default factory
- Media processing dependencies: openai-whisper, pillow, pillow-heif, moviepy, pydub
- Optional raw dependency group for RAW photo support (rawpy)
- ffmpeg availability check in gsift doctor command

## Task Commits

Each task was committed atomically:

1. **Task 1: Add VisionConfig and MediaConfig to config.py** - `b6ccb8f` (feat)
2. **Task 2: Add media processing dependencies to pyproject.toml** - `efad4e2` (chore)
3. **Task 3: Add ffmpeg health check to doctor command** - `7f30ffc` (feat)

## Files Created/Modified

- `src/gsift/core/config.py` - Added VisionConfig, MediaConfig models and ProfileConfig.media field
- `pyproject.toml` - Added media dependencies and raw optional group
- `src/gsift/cli/main.py` - Added ffmpeg health check in doctor command

## Decisions Made

- VisionConfig follows LLMConfig pattern for consistency (model, max_tokens, temperature fields)
- MediaConfig.enabled toggle allows easy disable of all media processing
- Default whisper_model="base" balances speed vs transcription quality
- Default max_video_duration=3600 (1 hour) prevents runaway processing
- ffmpeg check as warning (not failure) enables graceful degradation when not installed
- openai-whisper used instead of faster-whisper to avoid CTranslate2 complexity

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None - all dependencies resolved cleanly, verification passed.

## User Setup Required

None - no external service configuration required. Users may optionally install ffmpeg for video transcription support.

## Next Phase Readiness

- Configuration foundation ready for image description (07-02)
- Configuration foundation ready for video transcription (07-03)
- ffmpeg check helps users identify missing dependency
- Next plans can import MediaConfig and VisionConfig

---
*Phase: 07-media-processing*
*Plan: 01*
*Completed: 2026-02-03*
