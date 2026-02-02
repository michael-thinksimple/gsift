"""gsift core module.

This module provides core functionality for gsift:
- Configuration loading and validation
- XDG-compliant directory resolution
"""

from gsift.core.config import (
    GsiftConfig,
    ProfileConfig,
    ensure_data_dir,
    get_config_dir,
    get_config_file,
    get_data_dir,
    load_config,
)

__all__ = [
    "GsiftConfig",
    "ProfileConfig",
    "ensure_data_dir",
    "get_config_dir",
    "get_config_file",
    "get_data_dir",
    "load_config",
]
