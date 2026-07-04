# -*- coding: utf-8 -*-
"""
Transcript source helpers for Claw 2.0.

This restores the functional layer only: metadata subtitles, embedded subtitle
streams, Whisper fallback, and optional OCR. Obsidian output stays in the old
flat note format handled by claw_extract.py.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from claw_config import PROJECT_ROOT, get_ffmpeg_path, get_ffprobe_path

try:
    import opencc

    _CONVERTER = opencc.OpenCC("t2s")
except Exception:
    _CONVERTER = None


SUBTITLE_DIR = PROJECT_ROOT / "02_语音" / "subtitles"
SUBTITLE_DIR.mkdir(parents=True, exist_ok=True)

FFMPEG_PATH = get_ffmpeg_path()
FFPROBE_PATH = get_ffprobe_path()

TRANSCRIPT_MODES = {
    "smart": "智能优先（字幕优先，失败后转写）",
    "subtitle_only": "只抓字幕（无字幕则跳过转写）",
    "asr": "强制语音转写",
    "asr_ocr": "语音转写 + OCR 辅助",
}


@dataclass
class TranscriptResult:
    text: str = ""
    source: str = ""
    path: Path | None = None
    used_sources: list[str] = field(default_factory=list)
    resources: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def normalize_transcript_text(text: str) -> str:
    text = str(text or "").replace("\ufeff", "").strip()
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    if _CONVERTER and text:
        text = _CONVERTER.convert(text)
    return text.strip()


def parse_maybe_json(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, float) and str(value) == "nan":
        return None
    if isinstance(value, (dict, list)):
        return value
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return None
    if not (
        (text.startswith("{") and text.endswith("}"))
        or (text.startswith("[") and text.endswith("]"))
    ):
        return text
    try:
        return json.loads(text)
    except Exception:
        pass
    try:
        return ast.literal_eval(text)
    except Exception:
        return text


def safe_json_dump(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)


def _looks_like_sentence(text: str) -> bool:
    text = normalize_transcript_text(text)
    if len(text) < 4:
        return False
    if text.startswith(("http://", "https://")):
        return False
    if re.fullmatch(r"[\d\s:.,/_-]+", text):
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z]", text))


def _dedupe_lines(lines: list[str]) -> list[str]:
    result = []
    seen = set()
    last = ""
    for line in lines:
        clean = normalize_transcript_text(line)
        if not _looks_like_sentence(clean):
            continue
        key = re.sub(r"\s+", "", clean)
        if key == last or key in seen:
            continue
        result.append(clean)
        seen.add(key)
        last = key
    return result


_CONTEXT_KEYS = {
    "caption",
    "captions",
    "caption_info",
    "caption_infos",
    "subtitle",
    "subtitles",
    "subtitle_info",
    "subtitle_infos",
    "video_text",
    "video_texts",
    "voice_text",
    "voice_texts",
    "asr",
    "asr_text",
    "asr_texts",
    "ocr",
    "ocr_text",
    "ocr_texts",
    "sentence",
    "sentences",
    "sentence_list",
    "recognition",
    "recognitions",
}

_TEXT_KEYS = {
    "text",
    "word",
    "words",
    "content",
    "sentence",
    "caption",
    "subtitle",
    "asr_text",
    "ocr_text",
    "video_text",
}

_EXCLUDE_KEYS = {
    "desc",
    "title",
    "nickname",
    "signature",
    "share_desc",
    "text_extra",
    "url",
    "uri",
    "cover",
    "play_addr",
    "download_addr",
    "music",
    "music_info",
}


def _is_context_key(key: str) -> bool:
    key_l = key.lower()
    if key_l in _CONTEXT_KEYS:
        return True
    return any(token in key_l for token in ("caption", "subtitle", "video_text", "asr", "ocr"))


def _collect_text_candidates(obj: Any, lines: list[str], context: bool = False):
    obj = parse_maybe_json(obj)
    if isinstance(obj, dict):
        for key, value in obj.items():
            key_l = str(key).lower()
            if key_l in _EXCLUDE_KEYS and not context:
                continue
            next_context = context or _is_context_key(key_l)
            if next_context and key_l in _TEXT_KEYS and isinstance(value, str):
                lines.append(value)
            elif next_context and isinstance(value, str) and _looks_like_sentence(value):
                lines.append(value)
            _collect_text_candidates(value, lines, next_context)
    elif isinstance(obj, list):
        for item in obj:
            _collect_text_candidates(item, lines, context)
    elif context and isinstance(obj, str):
        lines.append(obj)


def extract_metadata_transcript(raw: Any) -> str:
    lines: list[str] = []
    _collect_text_candidates(raw, lines, context=False)
    return "\n".join(_dedupe_lines(lines)).strip()


def extract_metadata_transcript_from_row(row: dict) -> tuple[str, Path | None]:
    direct = normalize_transcript_text(row.get("metadata_transcript", ""))
    if direct:
        return direct, None

    transcript_path = row.get("metadata_transcript_path", "")
    if transcript_path and str(transcript_path).strip():
        path = Path(str(transcript_path))
        if path.exists():
            text = normalize_transcript_text(path.read_text(encoding="utf-8"))
            if text:
                return text, path

    for key in ("raw_metadata_path", "aweme_raw_path"):
        raw_path = row.get(key, "")
        if raw_path and str(raw_path).strip():
            path = Path(str(raw_path))
            if path.exists():
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    text = extract_metadata_transcript(raw)
                    if text:
                        return text, path
                except Exception:
                    continue

    for key in ("aweme_raw", "raw_item", "video_raw"):
        if key in row:
            text = extract_metadata_transcript(row.get(key))
            if text:
                return text, None

    return "", None


def _run_command(cmd: list[str]) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        return True, result.stdout
    except Exception as exc:
        return False, str(exc)


def _srt_to_plain_text(text: str) -> str:
    lines = []
    for line in text.splitlines():
        clean = line.strip()
        if not clean:
            continue
        if clean.isdigit():
            continue
        if "-->" in clean:
            continue
        lines.append(clean)
    return "\n".join(_dedupe_lines(lines))


def extract_embedded_subtitle(video_path: Path, content_id: str, log=print) -> tuple[str, Path | None]:
    if not video_path.exists():
        return "", None

    ffprobe = FFPROBE_PATH if FFPROBE_PATH.exists() else Path("ffprobe")
    ffmpeg = FFMPEG_PATH if FFMPEG_PATH.exists() else Path("ffmpeg")
    probe_cmd = [
        str(ffprobe),
        "-v",
        "error",
        "-select_streams",
        "s",
        "-show_entries",
        "stream=index",
        "-of",
        "json",
        str(video_path),
    ]
    ok, output = _run_command(probe_cmd)
    if not ok:
        return "", None

    try:
        streams = (json.loads(output or "{}")).get("streams") or []
    except Exception:
        return "", None
    if not streams:
        return "", None

    stream_index = streams[0].get("index")
    if stream_index is None:
        return "", None

    out_path = SUBTITLE_DIR / f"{content_id}_embedded.srt"
    cmd = [str(ffmpeg), "-y", "-i", str(video_path), "-map", f"0:{stream_index}", str(out_path)]
    ok, err = _run_command(cmd)
    if not ok or not out_path.exists():
        log(f"  [Subtitle] 内嵌字幕提取失败: {err}")
        return "", None

    raw = out_path.read_text(encoding="utf-8", errors="replace")
    return normalize_transcript_text(_srt_to_plain_text(raw)), out_path


def extract_ocr_transcript(
    video_path: Path,
    content_id: str,
    log=print,
    sample_interval: float = 1.0,
    crop_bottom_ratio: float = 0.42,
) -> tuple[str, Path | None, list[str]]:
    warnings: list[str] = []
    if not video_path.exists():
        return "", None, ["视频文件不存在，OCR 跳过"]

    try:
        import cv2
        from rapidocr_onnxruntime import RapidOCR
    except Exception:
        return "", None, ["未安装 rapidocr_onnxruntime 或 opencv-python，OCR 已跳过"]

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return "", None, ["无法打开视频，OCR 跳过"]

    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    duration = frame_count / fps if fps else 0
    step = max(int(fps * sample_interval), 1)
    engine = RapidOCR()
    rows: list[str] = []
    frame_no = 0

    while True:
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_no)
        ok, frame = cap.read()
        if not ok:
            break
        h = frame.shape[0]
        crop_start = max(0, int(h * (1 - crop_bottom_ratio)))
        crop = frame[crop_start:h, :]
        result, _ = engine(crop)
        if result:
            text = " ".join(str(item[1]).strip() for item in result if len(item) > 1 and str(item[1]).strip())
            if _looks_like_sentence(text):
                rows.append(text)
        frame_no += step
        if duration and frame_no / fps > duration:
            break

    cap.release()
    text = "\n".join(_dedupe_lines(rows)).strip()
    if not text:
        return "", None, warnings
    out_path = SUBTITLE_DIR / f"{content_id}_ocr.txt"
    out_path.write_text(text, encoding="utf-8")
    return text, out_path, warnings
