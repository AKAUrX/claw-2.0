# -*- coding: utf-8 -*-
"""Runtime configuration helpers for Claw 2.0."""

import json
import os
import shutil
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.resolve()
CONFIG_FILE = PROJECT_ROOT / "claw_settings.json"


def _load_settings() -> dict:
    if not CONFIG_FILE.exists():
        return {}
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _expand_config_path(raw: str) -> Path | None:
    value = str(raw or "").strip()
    if not value:
        return None
    value = os.path.expandvars(value)
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def get_config_path(key: str, default: str | Path | None = None) -> Path | None:
    settings = _load_settings()
    env_value = os.environ.get(f"CLAW_{key.upper()}")
    raw_value = env_value or settings.get(key) or default
    return _expand_config_path(str(raw_value)) if raw_value else None


def command_available(path: Path) -> bool:
    return path.exists() or shutil.which(str(path)) is not None


def get_ffmpeg_path() -> Path:
    configured = get_config_path("ffmpeg_path")
    if configured:
        return configured

    local = PROJECT_ROOT / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe"
    if local.exists():
        return local

    legacy = Path(r"C:\ffmpeg\bin\ffmpeg.exe")
    if legacy.exists():
        return legacy
    return Path("ffmpeg")


def get_ffprobe_path() -> Path:
    configured = get_config_path("ffprobe_path")
    if configured:
        return configured

    local = PROJECT_ROOT / "tools" / "ffmpeg" / "bin" / "ffprobe.exe"
    if local.exists():
        return local

    legacy = Path(r"C:\ffmpeg\bin\ffprobe.exe")
    if legacy.exists():
        return legacy
    return Path("ffprobe")


def get_obsidian_dir() -> Path:
    configured = get_config_path("obsidian_dir")
    if configured:
        return configured

    return PROJECT_ROOT / "03_输出" / "obsidian"


def ensure_directory(path: Path, fallback: Path | None = None) -> Path:
    try:
        path.mkdir(parents=True, exist_ok=True)
        return path
    except OSError:
        if fallback is None:
            raise
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback
