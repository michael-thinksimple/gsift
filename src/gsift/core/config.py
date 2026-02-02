"""Configuration loading for gsift.

This module provides XDG-compliant configuration handling:
- Config files stored in ~/.config/gsift/
- Data files stored in ~/.local/share/gsift/<profile>/
- YAML configuration with Pydantic validation
"""

from pathlib import Path
from typing import Optional

import yaml
from platformdirs import user_config_dir, user_data_dir
from pydantic import BaseModel, Field

APP_NAME = "gsift"


def get_config_dir() -> Path:
    """Get XDG config directory (~/.config/gsift/).

    Returns:
        Path to the configuration directory.
    """
    return Path(user_config_dir(APP_NAME))


def get_data_dir(profile: str = "default") -> Path:
    """Get XDG data directory for a profile (~/.local/share/gsift/<profile>/).

    Args:
        profile: Profile name for data isolation.

    Returns:
        Path to the profile's data directory.
    """
    return Path(user_data_dir(APP_NAME)) / profile


def get_config_file() -> Path:
    """Get path to config.yaml.

    Returns:
        Path to the configuration file.
    """
    return get_config_dir() / "config.yaml"


class ProfileConfig(BaseModel):
    """Configuration for a single profile."""

    service_account: Optional[str] = Field(
        default=None,
        description="Path to service account JSON file",
    )


class GsiftConfig(BaseModel):
    """Root configuration model for gsift."""

    require_profile: bool = Field(
        default=False,
        description="Require explicit --profile flag (no default profile)",
    )
    default_profile: str = Field(
        default="default",
        description="Default profile name when --profile not specified",
    )
    profiles: dict[str, ProfileConfig] = Field(
        default_factory=dict,
        description="Profile-specific configurations",
    )


def load_config(config_path: Optional[Path] = None) -> GsiftConfig:
    """Load and validate configuration from YAML file.

    Args:
        config_path: Path to config file. If None, uses default XDG location.

    Returns:
        Validated GsiftConfig instance.

    If the config file doesn't exist or is empty, returns default configuration.
    """
    if config_path is None:
        config_path = get_config_file()

    if not config_path.exists():
        return GsiftConfig()

    with open(config_path) as f:
        raw = yaml.safe_load(f)

    # Handle empty YAML files
    if raw is None:
        return GsiftConfig()

    return GsiftConfig.model_validate(raw)


def ensure_data_dir(profile: str = "default") -> Path:
    """Ensure profile data directory exists.

    Args:
        profile: Profile name for data isolation.

    Returns:
        Path to the profile's data directory (created if needed).
    """
    data_dir = get_data_dir(profile)
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir
