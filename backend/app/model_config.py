"""Resolved configuration for local, global and hybrid model routing."""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from enum import Enum

MODES = ("local", "global", "hybrid")


class PrivacyLevel(str, Enum):
    OFF = "off"
    BALANCED = "balanced"
    STRICT = "strict"


def resolve_mode(value: str) -> str:
    mode = value.strip().lower()
    if mode not in MODES:
        raise ValueError(f"Unknown model mode: {value}")
    return mode


def resolve_privacy(value: str) -> PrivacyLevel:
    return PrivacyLevel(value.strip().lower())


@dataclass(frozen=True)
class EndpointConfig:
    base_url: str
    model: str
    api_key: str = ""

    @property
    def enabled(self) -> bool:
        return bool(
            self.api_key
            or "localhost" in self.base_url
            or "127.0.0.1" in self.base_url
            or "host.docker.internal" in self.base_url
        )


@dataclass(frozen=True)
class ModelConfig:
    mode: str
    privacy_level: PrivacyLevel
    local: EndpointConfig
    global_endpoint: EndpointConfig | None

    @classmethod
    def from_env(cls) -> "ModelConfig":
        mode = resolve_mode(os.getenv("PRECHECK_MODEL_MODE", "hybrid"))
        privacy = resolve_privacy(os.getenv("PRECHECK_PRIVACY_LEVEL", "balanced"))
        local = EndpointConfig(
            base_url=os.getenv(
                "PRECHECK_LOCAL_BASE_URL", "http://localhost:11434/v1"
            ).strip().rstrip("/"),
            model=os.getenv("PRECHECK_LOCAL_MODEL", "qwen2.5:3b").strip(),
        )
        key = (
            os.getenv("PRECHECK_MODEL_API_KEY")
            or os.getenv("PRECHECK_GLOBAL_API_KEY")
            or ""
        ).strip()
        global_endpoint = None
        if key:
            global_endpoint = EndpointConfig(
                base_url=os.getenv(
                    "PRECHECK_MODEL_BASE_URL", "https://api.openai.com/v1"
                ).strip().rstrip("/"),
                model=os.getenv("PRECHECK_MODEL_NAME", "gpt-4o-mini").strip(),
                api_key=key,
            )
        return cls(
            mode=mode,
            privacy_level=privacy,
            local=local,
            global_endpoint=global_endpoint,
        )

    def with_overrides(self, overrides: dict | None) -> "ModelConfig":
        if not overrides:
            return self
        mode = resolve_mode(overrides.get("mode") or self.mode)
        privacy = resolve_privacy(
            overrides.get("privacy_level") or self.privacy_level.value
        )
        local = self.local
        if overrides.get("local_base_url") or overrides.get("local_model"):
            local = replace(
                local,
                base_url=(overrides.get("local_base_url") or local.base_url).rstrip("/"),
                model=overrides.get("local_model") or local.model,
            )
        global_endpoint = self.global_endpoint
        key = overrides.get("global_api_key")
        defaults = EndpointConfig(
            base_url="https://api.openai.com/v1", model="gpt-4o-mini"
        )
        if key:
            base = global_endpoint or defaults
            global_endpoint = replace(
                base,
                api_key=key,
                base_url=(overrides.get("global_base_url") or base.base_url).rstrip("/"),
                model=overrides.get("global_model") or base.model,
            )
        elif overrides.get("global_base_url") and global_endpoint:
            global_endpoint = replace(
                global_endpoint,
                base_url=overrides["global_base_url"].rstrip("/"),
            )
        if overrides.get("global_model") and global_endpoint:
            global_endpoint = replace(
                global_endpoint, model=overrides["global_model"]
            )
        return replace(
            self,
            mode=mode,
            privacy_level=privacy,
            local=local,
            global_endpoint=global_endpoint,
        )
