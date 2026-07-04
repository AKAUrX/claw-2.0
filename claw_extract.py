# -*- coding: utf-8 -*-
"""
Claw 2.0 Phase 2: Audio extraction (FFmpeg) + Transcription (Whisper).
"""

import asyncio
import subprocess
from datetime import datetime
from pathlib import Path

import re

import pandas as pd

from claw_config import (
    PROJECT_ROOT,
    command_available,
    ensure_directory,
    get_ffmpeg_path,
    get_obsidian_dir,
)
from claw_tag import extract_tags
from claw_subtitle import (
    SUBTITLE_DIR,
    TRANSCRIPT_MODES,
    TranscriptResult,
    extract_embedded_subtitle,
    extract_metadata_transcript_from_row,
    extract_ocr_transcript,
    normalize_transcript_text,
)

try:
    import opencc
    _CONVERTER = opencc.OpenCC("t2s")  # 繁体转简体
except Exception:
    _CONVERTER = None

FFMPEG_PATH = get_ffmpeg_path()


def _sanitize_filename(name: str) -> str:
    name = re.sub(r'[\\/*?:"<>|]', "", name)
    name = name.replace("\n", " ").replace("\r", " ").replace("\t", " ")
    name = name.strip()
    if not name:
        name = "untitled"
    return name


def _safe_int(value, default: int = 0) -> int:
    try:
        text = str(value).strip().lower()
        if not text or text == "nan":
            return default
        return int(float(value))
    except Exception:
        return default


def _format_likes_wan(likes: int) -> str:
    wan = _safe_int(likes) / 10000
    wan = round(wan, 1)
    if wan == int(wan):
        return f"{int(wan)}W"
    return f"{wan}W"
AUDIO_DIR = PROJECT_ROOT / "02_语音" / "audio"
TEXT_DIR = PROJECT_ROOT / "02_语音" / "text"
TXT_OUTPUT_DIR = PROJECT_ROOT / "03_输出" / "txt"
MD_OUTPUT_DIR = PROJECT_ROOT / "03_输出" / "md"
OBSIDIAN_DIR = ensure_directory(get_obsidian_dir(), PROJECT_ROOT / "03_输出" / "obsidian")

for d in (AUDIO_DIR, TEXT_DIR, TXT_OUTPUT_DIR, MD_OUTPUT_DIR):
    ensure_directory(d)


def _ensure_content_id(row: dict) -> str:
    cid = row.get("content_id")
    if cid and str(cid).strip():
        return str(cid).strip()
    # Fallback to video filename stem
    vp = row.get("video_path", "")
    if vp:
        return Path(vp).stem
    return "unknown"


def _ffmpeg_extract(video_path: Path, audio_path: Path) -> bool:
    if not command_available(FFMPEG_PATH):
        return False
    cmd = [
        str(FFMPEG_PATH),
        "-y",
        "-i", str(video_path),
        "-vn",
        "-acodec", "pcm_s16le",
        "-ar", "16000",
        "-ac", "1",
        str(audio_path),
    ]
    try:
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return True
    except subprocess.CalledProcessError:
        return False


def _whisper_transcribe(model, audio_path: Path) -> str:
    result = model.transcribe(
        str(audio_path),
        language="zh",
        initial_prompt="这是一段中文语音，请使用简体中文并添加合适的标点符号。",
    )
    text = result.get("text", "").strip()
    if _CONVERTER and text:
        text = _CONVERTER.convert(text)
    return text


def _build_txt_content(row: dict, whisper_text: str) -> str:
    likes = _safe_int(row.get("likes", 0))
    likes_label = _format_likes_wan(likes)
    lines = [
        f"[视频ID] {row.get('content_id', '')}",
        f"[作者] {row.get('author', '')}",
        f"[点赞数] {likes}",
        f"[链接] {row.get('content_url', '')}",
        f"[标签] {row.get('tags', '')}",
        "---",
        "[原标题]",
        row.get("title", ""),
        "",
        "[语音文案]",
        whisper_text,
    ]
    return "\n".join(lines)


def _build_md_content(row: dict, whisper_text: str) -> str:
    likes = _safe_int(row.get("likes", 0))
    likes_label = _format_likes_wan(likes)
    title = row.get("title", "")
    author = row.get("author", "")
    tags = row.get("tags", "")
    content_url = row.get("content_url", "")
    publish_time = row.get("publish_time", "")
    video_path = row.get("video_path", "")

    # ---- 阅读优化排版 ----
    raw = whisper_text.strip()
    # 1. 按句切分（保留标点）
    sentences = [s.strip() for s in re.split(r"([。?！])", raw) if s.strip()]
    # 把标点和前一句拼回去
    combined = []
    i = 0
    while i < len(sentences):
        if re.match(r"^[。?！]$", sentences[i]):
            if combined:
                combined[-1] += sentences[i]
            i += 1
        else:
            if i + 1 < len(sentences) and re.match(r"^[。?！]$", sentences[i + 1]):
                combined.append(sentences[i] + sentences[i + 1])
                i += 2
            else:
                combined.append(sentences[i])
                i += 1

    # 2. 摘要：前 3 句
    summary_sentences = combined[:3]
    summary = "".join(summary_sentences)

    # 3. 关键句加粗
    highlight_keywords = ["为什么", "如何", "怎么", "本质", "核心", "关键", "真相", "秘密", "底层逻辑", "误区"]
    formatted_body = []
    for s in combined:
        if any(kw in s for kw in highlight_keywords):
            s = f"**{s}**"
        formatted_body.append(s)
    body_text = "\n\n".join(formatted_body)

    # 4. 字数 & 预估阅读时间（300 字/分钟）
    char_count = len(raw.replace(" ", "").replace("\n", ""))
    read_min = max(1, round(char_count / 300))

    lines = [
        "---",
        f"author: {author}",
        f"likes: {likes_label}",
        f"tags: {tags}",
        f"content_url: {content_url}",
        f"publish_time: {publish_time}",
        f"video_path: {video_path}",
        "---",
        "",
        f"# {title}",
        "",
        "> 摘要",
        f"> {summary}",
        "",
        "## 语音文案",
        "",
        body_text,
        "",
        "---",
        f"*全文约 {char_count} 字，预估阅读时间 {read_min} 分钟*",
    ]
    return "\n".join(lines)


async def _resolve_transcript(
    model,
    row: dict,
    video_path: Path,
    audio_path: Path,
    text_path: Path,
    content_id: str,
    log=print,
    force_reprocess: bool = False,
    extraction_mode: str = "smart",
    enable_ocr: bool = False,
) -> TranscriptResult:
    """Resolve transcript by cache -> metadata/embedded subtitle -> ASR -> optional OCR."""
    mode = extraction_mode if extraction_mode in TRANSCRIPT_MODES else "smart"
    resources: dict[str, str] = {}
    warnings: list[str] = []

    if text_path.exists() and not force_reprocess:
        text = normalize_transcript_text(text_path.read_text(encoding="utf-8"))
        log(f"  [Skip] Transcription exists: {text_path.name}")
        return TranscriptResult(
            text=text,
            source="cache",
            path=text_path,
            used_sources=["cache"],
            resources={"cached_transcript": str(text_path)},
        )

    if mode in ("smart", "subtitle_only"):
        metadata_text, metadata_path = extract_metadata_transcript_from_row(row)
        if metadata_text:
            metadata_is_sufficient = len(metadata_text) >= 80 or not video_path.exists() or mode == "subtitle_only"
            if metadata_is_sufficient:
                out_path = SUBTITLE_DIR / f"{content_id}_metadata.txt"
                out_path.write_text(metadata_text, encoding="utf-8")
                text_path.write_text(metadata_text, encoding="utf-8")
                resources["raw_metadata_subtitle"] = str(out_path)
                if metadata_path:
                    resources["source_metadata"] = str(metadata_path)
                log(f"  [Subtitle] 使用接口/元数据字幕: chars={len(metadata_text)}")
                return TranscriptResult(
                    text=metadata_text,
                    source="metadata_subtitle",
                    path=text_path,
                    used_sources=["metadata_subtitle"],
                    resources=resources,
                )
            log(f"  [Subtitle] 接口文本过短（{len(metadata_text)} 字），继续尝试内嵌字幕/语音转写")

        if video_path.exists():
            embedded_text, embedded_path = await asyncio.to_thread(
                extract_embedded_subtitle, video_path, content_id, log
            )
            if embedded_text:
                text_path.write_text(embedded_text, encoding="utf-8")
                if embedded_path:
                    resources["raw_embedded_subtitle"] = str(embedded_path)
                log(f"  [Subtitle] 使用视频内嵌字幕: chars={len(embedded_text)}")
                return TranscriptResult(
                    text=embedded_text,
                    source="embedded_subtitle",
                    path=text_path,
                    used_sources=["embedded_subtitle"],
                    resources=resources,
                )

        if mode == "subtitle_only":
            warnings.append("未找到接口字幕或视频内嵌字幕，已按只抓字幕模式跳过 ASR")
            return TranscriptResult(warnings=warnings)

    if not video_path.exists():
        warnings.append("没有视频文件，无法执行语音转写")
        return TranscriptResult(warnings=warnings)

    if not audio_path.exists() or force_reprocess:
        log(f"  [FFmpeg] Extracting audio for {video_path.name} ...")
        success = await asyncio.to_thread(_ffmpeg_extract, video_path, audio_path)
        if not success:
            warnings.append("FFmpeg 提取音频失败")
            return TranscriptResult(warnings=warnings)
    else:
        log(f"  [Skip] Audio exists: {audio_path.name}")

    asr_text = ""
    if model is None:
        warnings.append("未加载 Whisper 模型，无法执行语音转写")
    else:
        log(f"  [Whisper] 开始转写 {audio_path.name} ...")
        try:
            asr_text = normalize_transcript_text(await asyncio.to_thread(_whisper_transcribe, model, audio_path))
            if asr_text:
                asr_path = SUBTITLE_DIR / f"{content_id}_asr.txt"
                asr_path.write_text(asr_text, encoding="utf-8")
                resources["raw_asr"] = str(asr_path)
        except Exception as e:
            warnings.append(f"Whisper 转写失败: {e}")

    ocr_text = ""
    if enable_ocr or mode == "asr_ocr":
        ocr_text, ocr_path, ocr_warnings = await asyncio.to_thread(
            extract_ocr_transcript, video_path, content_id, log
        )
        warnings.extend(ocr_warnings)
        if ocr_text and ocr_path:
            resources["raw_ocr"] = str(ocr_path)
            log(f"  [OCR] 识别画面文字: chars={len(ocr_text)}")

    final_text = asr_text or ocr_text
    used_sources = []
    source = ""
    if asr_text:
        used_sources.append("asr")
        source = "whisper"
    if ocr_text:
        used_sources.append("ocr")
        if not source:
            source = "ocr"

    if final_text:
        text_path.write_text(final_text, encoding="utf-8")
        return TranscriptResult(
            text=final_text,
            source=source,
            path=text_path,
            used_sources=used_sources,
            resources=resources,
            warnings=warnings,
        )

    return TranscriptResult(warnings=warnings)


async def _process_one(
    model,
    row: dict,
    log=print,
    force_reprocess=False,
    extraction_mode: str = "smart",
    enable_ocr: bool = False,
) -> dict:
    """Process a single video: extract audio, transcribe, generate txt/md."""
    content_id = _ensure_content_id(row)
    video_path_str = str(row.get("video_path", "") or "").strip()
    video_path = Path(video_path_str) if video_path_str else Path()
    display_name = video_path.name if video_path_str else content_id
    if video_path_str and not video_path.exists():
        log(f"  [Warn] Video not found: {video_path.name}，仍会尝试接口字幕/缓存")

    audio_path = AUDIO_DIR / f"{content_id}.wav"
    text_path = TEXT_DIR / f"{content_id}.txt"

    # Human-readable base name for output files
    author = _sanitize_filename(str(row.get("author", "")))
    title = _sanitize_filename(str(row.get("title", "")))
    likes_label = _format_likes_wan(row.get("likes", 0))
    output_base = f"{author}_{likes_label}_{title}" if author and title else content_id
    if len(output_base) > 150:
        output_base = output_base[:150]
    txt_output_path = TXT_OUTPUT_DIR / f"{output_base}.txt"
    md_output_path = MD_OUTPUT_DIR / f"{output_base}.md"

    # Obsidian filename with date prefix
    obsidian_name = f"{datetime.now().strftime('%Y%m%d')}_{author}_{likes_label}_{title}.md"
    if len(obsidian_name) > 200:
        obsidian_name = obsidian_name[:200] + ".md"
    obsidian_path = OBSIDIAN_DIR / obsidian_name

    transcript = await _resolve_transcript(
        model,
        row,
        video_path,
        audio_path,
        text_path,
        content_id,
        log=log,
        force_reprocess=force_reprocess,
        extraction_mode=extraction_mode,
        enable_ocr=enable_ocr,
    )

    for warning in transcript.warnings:
        log(f"  [Warn] {warning}")

    whisper_text = transcript.text.strip()
    if not whisper_text:
        log(f"  [Warn] Empty transcription for {display_name}")

    # 3. Tags
    tags = extract_tags(row.get("title", ""))
    row["tags"] = tags
    row["whisper_text"] = whisper_text
    row["transcript_source"] = transcript.source
    row["extraction_sources"] = ", ".join(transcript.used_sources)
    row["transcript_path"] = str(transcript.path or text_path)

    # 4. Write TXT
    txt_content = _build_txt_content(row, whisper_text)
    txt_output_path.write_text(txt_content, encoding="utf-8")
    row["txt_path"] = str(txt_output_path)

    # 5. Write MD (local + Obsidian)
    md_content = _build_md_content(row, whisper_text)
    md_output_path.write_text(md_content, encoding="utf-8")
    obsidian_path.write_text(md_content, encoding="utf-8")
    row["md_path"] = str(md_output_path)

    log(f"  [Done] {display_name} -> source={transcript.source}, tags={tags}, chars={len(whisper_text)}")
    return row


async def process_excel(
    excel_path: Path,
    model,
    log=print,
    progress_callback=None,
    force_reprocess=False,
    extraction_mode: str = "smart",
    enable_ocr: bool = False,
) -> Path | None:
    """Process videos referenced by an Excel file."""
    if not excel_path.exists():
        log(f"[Error] Excel not found: {excel_path}")
        return None

    log(f"[Load] {excel_path.name}")
    df = pd.read_excel(excel_path)

    # Ensure string columns to avoid float64 dtype conflicts when assigning paths
    for col in ("whisper_text", "transcript_source", "extraction_sources", "transcript_path", "tags", "txt_path", "md_path"):
        if col not in df.columns:
            df[col] = ""
        else:
            df[col] = df[col].astype("object")

    total = len(df)
    processed = 0
    skipped = 0

    for idx, row in df.iterrows():
        row_dict = row.to_dict()
        video_path_str = row_dict.get("video_path", "")
        content_id = _ensure_content_id(row_dict)

        if progress_callback:
            progress_callback(idx, total, f"处理 {content_id} ...")

        # Check if already fully processed
        text_path = TEXT_DIR / f"{content_id}.txt"
        if not force_reprocess and text_path.exists() and video_path_str and Path(video_path_str).exists():
            log(f"[{idx + 1}/{total}] {content_id}: already processed, loading cached text ...")
            whisper_text = text_path.read_text(encoding="utf-8").strip()
            tags = extract_tags(row_dict.get("title", ""))
            df.at[idx, "whisper_text"] = whisper_text
            df.at[idx, "tags"] = tags
            # Rebuild human-readable paths in case naming rules changed
            author = _sanitize_filename(str(row_dict.get("author", "")))
            title = _sanitize_filename(str(row_dict.get("title", "")))
            likes_label = _format_likes_wan(int(row_dict.get("likes", 0) or 0))
            output_base = f"{author}_{likes_label}_{title}" if author and title else content_id
            if len(output_base) > 150:
                output_base = output_base[:150]
            df.at[idx, "txt_path"] = str(TXT_OUTPUT_DIR / f"{output_base}.txt")
            df.at[idx, "md_path"] = str(MD_OUTPUT_DIR / f"{output_base}.md")
            skipped += 1
            continue

        log(f"[{idx + 1}/{total}] Processing {content_id} ...")
        updated_row = await _process_one(
            model,
            row_dict,
            log=log,
            force_reprocess=force_reprocess,
            extraction_mode=extraction_mode,
            enable_ocr=enable_ocr,
        )
        df.at[idx, "whisper_text"] = updated_row.get("whisper_text", "")
        df.at[idx, "transcript_source"] = updated_row.get("transcript_source", "")
        df.at[idx, "extraction_sources"] = updated_row.get("extraction_sources", "")
        df.at[idx, "transcript_path"] = updated_row.get("transcript_path", "")
        df.at[idx, "tags"] = updated_row.get("tags", "")
        df.at[idx, "txt_path"] = updated_row.get("txt_path", "")
        df.at[idx, "md_path"] = updated_row.get("md_path", "")
        processed += 1

    if progress_callback:
        progress_callback(total, total, "保存 Excel ...")

    # Save final Excel
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    final_dir = PROJECT_ROOT / "03_输出"
    final_dir.mkdir(parents=True, exist_ok=True)
    final_path = final_dir / f"claw_phase2_{timestamp}.xlsx"
    df.to_excel(final_path, index=False)

    log(f"[Summary] Total: {total}, Processed: {processed}, Skipped: {skipped}")
    log(f"[Excel Saved] {final_path}")
    return final_path


async def process_single_row(
    row: dict,
    model=None,
    log=print,
    force_reprocess=False,
    extraction_mode: str = "smart",
    enable_ocr: bool = False,
) -> dict:
    """Process one metadata row and write transcript outputs + old-style Obsidian note."""
    content_id = _ensure_content_id(row)
    log(f"[Single Extract] Processing {content_id} ...")
    return await _process_one(
        model,
        dict(row),
        log=log,
        force_reprocess=force_reprocess,
        extraction_mode=extraction_mode,
        enable_ocr=enable_ocr,
    )


async def process_videos_folder(
    model,
    log=print,
    progress_callback=None,
    force_reprocess=False,
    extraction_mode: str = "smart",
    enable_ocr: bool = False,
) -> Path | None:
    """Process all MP4 files in 01_采集/videos/ without requiring an Excel."""
    video_dir = PROJECT_ROOT / "01_采集" / "videos"
    if not video_dir.exists():
        log("[Error] videos folder not found")
        return None

    mp4_files = sorted(video_dir.glob("*.mp4"))
    if not mp4_files:
        log("[Error] No MP4 files found")
        return None

    total = len(mp4_files)
    processed = 0
    results = []

    for idx, mp4_path in enumerate(mp4_files):
        content_id = mp4_path.stem
        text_path = TEXT_DIR / f"{content_id}.txt"

        if progress_callback:
            progress_callback(idx, total, f"处理 {content_id} ...")

        row = {
            "content_id": content_id,
            "author": "",
            "title": "",
            "likes": 0,
            "comments": 0,
            "shares": 0,
            "content_url": "",
            "publish_time": "",
            "video_url": "",
            "fetched_at": "",
            "video_path": str(mp4_path),
            "txt_path": "",
            "md_path": "",
        }

        if not force_reprocess and text_path.exists():
            log(f"[{idx + 1}/{total}] {content_id}: already processed, loading cached text ...")
            whisper_text = text_path.read_text(encoding="utf-8").strip()
            row["whisper_text"] = whisper_text
            row["tags"] = extract_tags(row["title"])
            # Rebuild human-readable paths
            output_base = content_id
            if len(output_base) > 150:
                output_base = output_base[:150]
            row["txt_path"] = str(TXT_OUTPUT_DIR / f"{output_base}.txt")
            row["md_path"] = str(MD_OUTPUT_DIR / f"{output_base}.md")
        else:
            log(f"[{idx + 1}/{total}] Processing {content_id} ...")
            updated_row = await _process_one(
                model,
                row,
                log=log,
                force_reprocess=force_reprocess,
                extraction_mode=extraction_mode,
                enable_ocr=enable_ocr,
            )
            row = updated_row
            processed += 1

        results.append(row)

    if progress_callback:
        progress_callback(total, total, "保存 Excel ...")

    df = pd.DataFrame(results)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    final_dir = PROJECT_ROOT / "03_输出"
    final_dir.mkdir(parents=True, exist_ok=True)
    final_path = final_dir / f"claw_phase2_{timestamp}.xlsx"
    df.to_excel(final_path, index=False)

    log(f"[Summary] Total: {total}, Newly processed: {processed}")
    log(f"[Excel Saved] {final_path}")
    return final_path
