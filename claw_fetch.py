# -*- coding: utf-8 -*-
"""
Claw 2.0 Phase 1: Fetch + Filter + Download
Directly uses TikTokDownloader's internal APIs (Search, Account)
and handles data extraction / video download / Excel export locally.
"""

import argparse
import asyncio
import re
import sys
import traceback
from datetime import datetime
from pathlib import Path

import httpx
import pandas as pd

TKD_DIR = Path(__file__).parent / "TikTokDownloader"
sys.path.insert(0, str(TKD_DIR))

from src.config import Parameter, Settings
from src.custom import PROJECT_ROOT
from src.manager import Database, DownloadRecorder
from src.module import Cookie
from src.record import BaseLogger
from src.tools import ColorfulConsole
from src.interface import Search, Account, Detail
from src.models import VideoSearch
from src.link import Extractor as LinkExtractor
from claw_search_playwright import fetch_search_playwright
from claw_subtitle import extract_metadata_transcript, safe_json_dump

PROJECT_ROOT_NEW = Path(__file__).parent.resolve()
RAW_DATA_DIR = PROJECT_ROOT_NEW / "01_采集" / "raw_data"
RAW_METADATA_DIR = RAW_DATA_DIR / "metadata"
RAW_TRANSCRIPT_DIR = RAW_DATA_DIR / "transcripts"
VIDEO_DIR = PROJECT_ROOT_NEW / "01_采集" / "videos"

DEFAULT_KEYWORDS = [
    "知识", "认知", "思维", "学习", "成长",
    "经济", "商业", "投资", "理财", "财富",
    "心理学", "社会学", "哲学", "人生智慧",
    "个人成长", "自我提升", "职场", "创业",
]


def load_cookie() -> str:
    cookie_file = TKD_DIR / "cookie.txt"
    if cookie_file.exists():
        return cookie_file.read_text(encoding="utf-8").strip()
    return ""


def sanitize_filename(name: str) -> str:
    """Remove characters that are illegal in Windows filenames."""
    name = re.sub(r'[\\/*?:"<>|]', "", name)
    name = name.replace("\n", " ").replace("\r", " ").replace("\t", " ")
    name = name.strip()
    if not name:
        return "untitled"
    return name


def format_likes_wan(likes: int) -> str:
    """Convert raw likes count to X.YW format."""
    likes = safe_int(likes)
    wan = likes / 10000
    # Round to 1 decimal place
    wan = round(wan, 1)
    # If it's a whole number, drop the decimal
    if wan == int(wan):
        return f"{int(wan)}W"
    return f"{wan}W"


def safe_int(value, default: int = 0) -> int:
    try:
        text = str(value).strip().lower()
        if not text or text == "nan":
            return default
        return int(float(value))
    except Exception:
        return default


async def init_parameter():
    """Initialize a minimal TikTokDownloader Parameter instance."""
    console = ColorfulConsole()
    settings = Settings(PROJECT_ROOT, console)
    cookie_obj = Cookie(settings, console)

    db = Database()
    await db.__aenter__()

    recorder = DownloadRecorder(db, False, console)

    settings_data = settings.read()
    cookie_str = load_cookie()
    settings_data["cookie"] = cookie_str
    settings_data["run_command"] = ""

    parameter = Parameter(
        settings,
        cookie_obj,
        logger=BaseLogger,
        console=console,
        recorder=recorder,
        **settings_data,
    )
    parameter.set_headers_cookie()
    await parameter.update_params()
    return parameter, db, cookie_str


def extract_video_info(raw_item: dict) -> dict | None:
    """Extract video metadata from Douyin API raw response."""
    data = raw_item.get("aweme_info", raw_item)
    if not isinstance(data, dict):
        return None

    stats = data.get("statistics", {}) or {}
    author = data.get("author", {}) or {}
    video = data.get("video", {}) or {}

    aweme_id = data.get("aweme_id") or stats.get("aweme_id")
    if not aweme_id:
        return None

    # Prefer download_addr, fallback to play_addr
    download_addr = video.get("download_addr", {}) or {}
    play_addr = video.get("play_addr", {}) or {}
    url_list = download_addr.get("url_list", []) or play_addr.get("url_list", [])
    video_url = url_list[0] if url_list else None

    create_time = data.get("create_time")
    publish_time = ""
    if create_time:
        try:
            publish_time = datetime.fromtimestamp(int(create_time)).strftime("%Y-%m-%d %H:%M:%S")
        except (ValueError, OSError):
            publish_time = str(create_time)

    return {
        "content_id": str(aweme_id),
        "author": author.get("nickname", ""),
        "title": (data.get("desc") or "").strip(),
        "likes": safe_int(stats.get("digg_count", 0)),
        "comments": safe_int(stats.get("comment_count", 0)),
        "shares": safe_int(stats.get("share_count", 0)),
        "content_url": f"https://www.douyin.com/video/{aweme_id}",
        "publish_time": publish_time,
        "video_url": video_url,
        "video_raw": video,
        "raw_metadata_path": "",
        "metadata_transcript": extract_metadata_transcript(data),
        "metadata_transcript_path": "",
        "metadata_transcript_preview": "",
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "video_path": "",
        "txt_path": "",
    }


def save_metadata_artifacts(info: dict, raw_item: dict | None) -> dict:
    """Persist raw API metadata and long metadata transcript outside Excel."""
    content_id = str(info.get("content_id", "") or "").strip()
    if not content_id:
        return info

    RAW_METADATA_DIR.mkdir(parents=True, exist_ok=True)
    RAW_TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)

    if raw_item:
        metadata_path = RAW_METADATA_DIR / f"{content_id}.json"
        metadata_path.write_text(safe_json_dump(raw_item), encoding="utf-8")
        info["raw_metadata_path"] = str(metadata_path)

    metadata_transcript = str(info.get("metadata_transcript", "") or "").strip()
    if metadata_transcript:
        transcript_path = RAW_TRANSCRIPT_DIR / f"{content_id}_metadata.txt"
        transcript_path.write_text(metadata_transcript, encoding="utf-8")
        info["metadata_transcript_path"] = str(transcript_path)
        info["metadata_transcript_preview"] = metadata_transcript[:500]
        info["metadata_transcript"] = ""

    return info


def pick_video_url(video_raw: dict, quality: str) -> str:
    """Select video URL based on quality preference."""
    if not isinstance(video_raw, dict):
        return ""

    if quality == "watermark":
        download_addr = video_raw.get("download_addr", {}) or {}
        urls = download_addr.get("url_list", [])
        if urls:
            return urls[0]

    # For hd/sd, try bit_rate list (no watermark)
    bit_rates = video_raw.get("bit_rate", []) or []
    if bit_rates and isinstance(bit_rates, list):
        candidates = []
        for br in bit_rates:
            if not isinstance(br, dict):
                continue
            play_addr = br.get("play_addr", {}) or {}
            urls = play_addr.get("url_list", [])
            if urls:
                candidates.append({
                    "height": play_addr.get("height", 0) or 0,
                    "width": play_addr.get("width", 0) or 0,
                    "bit_rate": br.get("bit_rate", 0) or 0,
                    "url": urls[0],
                })
        if candidates:
            if quality == "sd":
                candidates.sort(key=lambda x: (x["height"] + x["width"], x["bit_rate"]))
            else:
                candidates.sort(key=lambda x: (x["height"] + x["width"], x["bit_rate"]), reverse=True)
            return candidates[0]["url"]

    # Fallback to default play_addr
    play_addr = video_raw.get("play_addr", {}) or {}
    urls = play_addr.get("url_list", [])
    return urls[0] if urls else ""


async def download_video(client: httpx.AsyncClient, video_url: str, save_path: Path, headers: dict, log=print):
    """Download a single MP4 video with progress logging."""
    try:
        async with client.stream("GET", video_url, headers=headers, follow_redirects=True, timeout=120) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get("content-length", 0) or 0)
            save_path.parent.mkdir(parents=True, exist_ok=True)
            downloaded = 0
            last_logged_mb = -1
            with open(save_path, "wb") as f:
                async for chunk in resp.aiter_bytes(chunk_size=65536):
                    f.write(chunk)
                    downloaded += len(chunk)
                    downloaded_mb = downloaded // (1024 * 1024)
                    if downloaded_mb > last_logged_mb:
                        last_logged_mb = downloaded_mb
                        if total > 0:
                            pct = int(downloaded * 100 / total)
                            log(f"    [Download] {save_path.name}  {downloaded_mb}MB / {total // (1024 * 1024)}MB ({pct}%)")
                        else:
                            log(f"    [Download] {save_path.name}  {downloaded_mb}MB ...")
        log(f"    [Download Done] {save_path.name}")
        return True
    except Exception as e:
        log(f"    [Download Error] {save_path.name}: {e}")
        return False


async def download_info_video(parameter, info: dict, quality: str = "hd", log=print) -> str:
    """Download one video represented by extract_video_info()."""
    content_id = str(info.get("content_id", "") or "")
    author = sanitize_filename(str(info.get("author", "")))
    likes = safe_int(info.get("likes", 0))
    likes_label = format_likes_wan(likes)
    title = sanitize_filename(str(info.get("title", "")))

    base_name = f"{author}_{likes_label}_{title}" if author or title else content_id
    max_len = 180
    if len(base_name) > max_len:
        base_name = base_name[:max_len]
    save_path = VIDEO_DIR / f"{base_name}.mp4"

    if save_path.exists():
        log(f"[Download] Skip {save_path.name} (already exists)")
        return str(save_path)

    video_raw = info.get("video_raw", {})
    video_url = pick_video_url(video_raw, quality)
    if not video_url:
        log(f"[Download] Skip {content_id}: no video URL")
        return ""

    async with httpx.AsyncClient(timeout=120) as client:
        success = await download_video(client, video_url, save_path, parameter.headers_download, log=log)
    return str(save_path) if success else ""


async def process_and_download(parameter, items: list, min_likes: int, download_count: int, quality: str = "hd", concurrency: int = 3, log=print):
    """Filter, sort, download videos concurrently and save Excel."""
    if not items:
        log("[Result] No items found")
        return None

    items = [save_metadata_artifacts(item, item.get("raw_item")) for item in items]
    df = pd.DataFrame(items)
    df["likes"] = pd.to_numeric(df["likes"], errors="coerce").fillna(0).astype(int)
    df_filtered = df[df["likes"] >= min_likes].copy()
    df_filtered = df_filtered.sort_values("likes", ascending=False)
    df_filtered = df_filtered.head(download_count)

    log(f"[Filter] Raw: {len(df)} -> Filtered: {len(df_filtered)} (>= {min_likes}, top {download_count})")

    if df_filtered.empty:
        log("[Result] No videos match criteria")
        return None

    headers = parameter.headers_download
    semaphore = asyncio.Semaphore(concurrency)

    async def download_one(idx, row):
        content_id = row["content_id"]
        author = sanitize_filename(str(row.get("author", "")))
        likes = safe_int(row.get("likes", 0))
        likes_label = format_likes_wan(likes)
        title = sanitize_filename(str(row.get("title", "")))

        base_name = f"{author}_{likes_label}_{title}"
        max_len = 180
        if len(base_name) > max_len:
            base_name = base_name[:max_len]
        save_path = VIDEO_DIR / f"{base_name}.mp4"

        if save_path.exists():
            log(f"[{idx + 1}/{len(df_filtered)}] Skip {base_name}.mp4 (already exists)")
            return idx, str(save_path)

        video_raw = row.get("video_raw", {})
        video_url = pick_video_url(video_raw, quality)
        if not video_url:
            log(f"[{idx + 1}/{len(df_filtered)}] Skip {content_id}: no video URL")
            return idx, ""

        async with semaphore:
            log(f"[{idx + 1}/{len(df_filtered)}] Downloading {base_name}.mp4 ...")
            async with httpx.AsyncClient(timeout=120) as client:
                success = await download_video(client, video_url, save_path, headers, log=log)
        if success:
            return idx, str(save_path)
        return idx, ""

    tasks = [asyncio.create_task(download_one(idx, row)) for idx, row in df_filtered.iterrows()]
    results = await asyncio.gather(*tasks)
    for idx, video_path in results:
        if video_path:
            df_filtered.at[idx, "video_path"] = video_path

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    excel_path = RAW_DATA_DIR / f"claw_phase1_{timestamp}.xlsx"
    df_filtered.drop(columns=["raw_item", "video_raw"], errors="ignore").to_excel(excel_path, index=False)
    log(f"[Excel Saved] {excel_path}")
    log("[Done] Phase 1 complete")
    return excel_path, df_filtered


async def fetch_search(parameter, cookie: str, keywords: list, min_likes: int, download_count: int, sort_type: int = 1, quality: str = "hd", log=print):
    """Search mode: query Douyin by keywords via Playwright browser automation."""
    all_items = []
    log(f"[Search] Keywords: {', '.join(keywords)}")

    for keyword in keywords:
        try:
            # Playwright 搜索必须使用原始 cookie，不要用 update_params 后的 cookie
            # 因为 msToken 与 Playwright 的浏览器环境不匹配会导致抖音只返回 2 页（20条）数据
            raw_items = await fetch_search_playwright(cookie, keyword, pages=12, sort_type=sort_type, log=log)
        except Exception as e:
            err_msg = f"[Search Error] '{keyword}': {type(e).__name__}: {e}"
            log(err_msg)
            log(traceback.format_exc())
            continue

        for item in raw_items:
            info = extract_video_info(item)
            if info:
                info["raw_item"] = item
                all_items.append(info)

        log(f"[Search] '{keyword}' done. Total items so far: {len(all_items)}")

    return await process_and_download(parameter, all_items, min_likes, download_count, quality=quality, log=log)


async def fetch_user(parameter, cookie: str, user_url: str, min_likes: int, download_count: int, quality: str = "hd", log=print):
    """User mode: fetch videos from a user's profile."""
    link_ext = LinkExtractor(parameter)
    sec_uids = link_ext.user(user_url)
    if not sec_uids:
        log("[Error] 无法从链接中提取 sec_uid")
        return None

    sec_uid = sec_uids[0]

    # Handle personal homepage alias like "self"
    if sec_uid in ("self", "me") or len(sec_uid) < 20:
        log("[Info] 检测到个人主页别名，尝试解析真实 sec_uid...")
        try:
            resp = await parameter.client.get(
                user_url,
                headers=parameter.headers,
                follow_redirects=True,
                timeout=30,
            )
            final_url = str(resp.url)
            redirected_uids = link_ext.user(final_url)
            if redirected_uids and len(redirected_uids[0]) > 20:
                sec_uid = redirected_uids[0]
                log(f"[Info] 解析成功，sec_uid: {sec_uid[:30]}...")
            else:
                log(f"[Error] 无法解析个人主页的真实 sec_uid，请手动复制博主主页的完整链接（包含 MS4wLjAB... 的格式）")
                return None
        except Exception as e:
            log(f"[Error] 解析个人主页失败: {e}")
            return None

    log(f"[User] sec_uid: {sec_uid[:40]}...")

    account = Account(parameter, cookie=cookie, sec_user_id=sec_uid, tab="post", pages=10)
    # Fix: Account overwrites headers Cookie with raw cookie, losing msToken updates
    account.headers["Cookie"] = parameter.headers["Cookie"]
    try:
        await account.run()
    except Exception as e:
        log(f"[Account Error] {e}")
        return None

    all_items = []
    for item in account.response:
        if isinstance(item, dict):
            info = extract_video_info(item)
            if info:
                info["raw_item"] = item
                all_items.append(info)

    log(f"[User] fetched {len(all_items)} items")
    return await process_and_download(parameter, all_items, min_likes, download_count, quality=quality, log=log)


async def fetch_single_work(
    parameter,
    cookie: str,
    work_text: str,
    download: bool = True,
    quality: str = "hd",
    log=print,
):
    """Fetch one Douyin work by pasted URL/share text, optionally download it."""
    link_ext = LinkExtractor(parameter)
    detail_ids = link_ext.detail(work_text)
    if not detail_ids:
        try:
            detail_ids = await link_ext.run(work_text, type_="detail")
        except Exception as e:
            log(f"[Single] 短链重定向解析失败: {e}")
            detail_ids = []
    if not detail_ids:
        log("[Single] 无法从链接中解析作品 ID")
        return None

    detail_id = detail_ids[0]
    log(f"[Single] 作品 ID: {detail_id}")

    detail = Detail(parameter, cookie=cookie, detail_id=detail_id)
    detail.headers["Cookie"] = parameter.headers["Cookie"]
    try:
        await detail.run()
    except Exception as e:
        log(f"[Single Error] 获取作品详情失败: {e}")
        return None

    raw_item = detail.response
    if not isinstance(raw_item, dict):
        log("[Single Error] 作品详情返回为空")
        return None

    info = extract_video_info(raw_item)
    if not info:
        log("[Single Error] 作品详情解析失败")
        return None

    info["raw_item"] = raw_item
    info = save_metadata_artifacts(info, raw_item)

    if download:
        info["video_path"] = await download_info_video(parameter, info, quality=quality, log=log)
    else:
        log("[Single] 已跳过视频下载，仅使用接口字幕/元数据")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    excel_path = RAW_DATA_DIR / f"claw_single_{timestamp}.xlsx"
    df = pd.DataFrame([info])
    df.drop(columns=["raw_item", "video_raw"], errors="ignore").to_excel(excel_path, index=False)
    log(f"[Excel Saved] {excel_path}")
    return excel_path, df, info


async def run_fetch(
    mode: str,
    min_likes: int,
    download_count: int,
    keywords=None,
    user_url=None,
    work_url=None,
    download: bool = True,
    sort_type: int = 1,
    quality: str = "hd",
    log=print,
):
    """High-level entry for GUI: init -> fetch -> cleanup in one async flow."""
    parameter, db, cookie = await init_parameter()
    if not cookie:
        log("[Error] Cookie not found. 请先前往配置页面设置 Cookie")
        await db.__aexit__(None, None, None)
        return None

    try:
        if mode == "search":
            kw = keywords or DEFAULT_KEYWORDS
            return await fetch_search(parameter, cookie, kw, min_likes, download_count, sort_type=sort_type, quality=quality, log=log)
        elif mode == "user":
            if not user_url:
                log("[Error] 博主主页链接为空")
                return None
            return await fetch_user(parameter, cookie, user_url, min_likes, download_count, quality=quality, log=log)
        elif mode == "single":
            if not work_url:
                log("[Error] 作品链接为空")
                return None
            return await fetch_single_work(parameter, cookie, work_url, download=download, quality=quality, log=log)
    finally:
        await parameter.close_client()
        await db.__aexit__(None, None, None)


async def run(args):
    print("=" * 60)
    print("Claw 2.0 Phase 1: Fetch + Filter + Download")
    print("=" * 60)

    result = await run_fetch(
        mode=args.mode,
        min_likes=args.min_likes,
        download_count=args.download_count,
        keywords=args.keywords,
        user_url=args.user_url,
        log=print,
    )
    return result


def main():
    parser = argparse.ArgumentParser(description="Claw 2.0 Phase 1")
    parser.add_argument("--mode", choices=["search", "user"], required=True)
    parser.add_argument("--min-likes", type=int, default=100000)
    parser.add_argument("--download-count", type=int, default=50)
    parser.add_argument("--keywords", nargs="+", default=None)
    parser.add_argument("--user-url", type=str, default=None)
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
