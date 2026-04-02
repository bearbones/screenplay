"""Runtime configuration loading.

Currently a placeholder — will be fleshed out when platform bridges
(Matrix, etc.) need credentials and homeserver configuration.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class BridgeConfig:
    """Configuration for a specific platform bridge."""

    type: str = "console"
    homeserver: str | None = None
    characters: dict[str, dict[str, str]] = field(default_factory=dict)


@dataclass
class Config:
    bridge: BridgeConfig = field(default_factory=BridgeConfig)


def load_config(path: str | Path | None = None) -> Config:
    """Load configuration from a YAML file, or return defaults."""
    if path is None:
        return Config()
    with open(path) as f:
        data = yaml.safe_load(f) or {}
    bridge_data = data.get("bridge", {})
    return Config(
        bridge=BridgeConfig(
            type=bridge_data.get("type", "console"),
            homeserver=bridge_data.get("homeserver"),
            characters=bridge_data.get("characters", {}),
        )
    )
