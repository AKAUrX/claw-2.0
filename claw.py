# -*- coding: utf-8 -*-
"""
Claw 2.0 - Phase 1: Fetch + Filter + Download
Main entry with interactive menu and CLI support.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.resolve()
TIKTOK_DIR = PROJECT_ROOT / "TikTokDownloader"
FETCH_SCRIPT = PROJECT_ROOT / "claw_fetch.py"

DEFAULT_KEYWORDS = [
    "知识", "认知", "思维", "学习", "成长",
    "经济", "商业", "投资", "理财", "财富",
    "心理学", "社会学", "哲学", "人生智慧",
    "个人成长", "自我提升", "职场", "创业",
]


def print_header():
    print("=" * 60)
    print(" " * 18 + "CLAW 2.0")
    print("=" * 60)
    print()


def normalize_cookie(raw: str) -> str:
    """Support both Header String and Cookie-Editor JSON export."""
    raw = raw.strip()
    if raw.startswith("["):
        try:
            items = json.loads(raw)
            pairs = [f"{i['name']}={i['value']}" for i in items if "name" in i and "value" in i]
            return "; ".join(pairs)
        except (json.JSONDecodeError, KeyError, TypeError):
            return raw
    return raw


def setup_cookie():
    """Setup Douyin cookie manually."""
    print("=" * 60)
    print("STEP 1: Login Douyin")
    print("=" * 60)
    print()
    print("1. Open: https://www.douyin.com/")
    print("2. Click 'Login' (top right)")
    print("3. Scan QR code with phone")
    print("4. Wait until logged in")
    print()
    input("Press Enter after logged in...")

    print()
    print("=" * 60)
    print("STEP 2: Export Cookie (Cookie-Editor)")
    print("=" * 60)
    print()
    print("1. Click Cookie-Editor icon (top right of Chrome)")
    print("2. Click the 'Export' button at bottom")
    print("3. Choose format: 'Header String' (recommended)")
    print("4. Click 'Copy'")
    print()
    print("Now paste it here and press Enter:")
    print("-" * 60)

    cookie_raw = input().strip()
    if cookie_raw:
        cookie = normalize_cookie(cookie_raw)
        cookie_file = TIKTOK_DIR / "cookie.txt"
        cookie_file.write_text(cookie, encoding="utf-8")
        print()
        print("=" * 60)
        print("[OK] Cookie saved successfully!")
        print("=" * 60)
    else:
        print("[Error] No cookie pasted")


def fetch_by_keywords():
    """Fetch by keywords."""
    print("\n[Mode: Keyword Search]")
    print(f"Default keywords: {', '.join(DEFAULT_KEYWORDS[:5])}...")

    keywords = input("Keywords (comma separated, or Enter for default): ").strip()
    if not keywords:
        keywords = None

    likes = input("Min likes (default 100000): ").strip()
    likes = int(likes) if likes.isdigit() else 100000

    count = input("Download count (default 50): ").strip()
    count = int(count) if count.isdigit() else 50

    cmd = [
        sys.executable,
        str(FETCH_SCRIPT),
        "--mode", "search",
        "--min-likes", str(likes),
        "--download-count", str(count),
    ]
    if keywords:
        cmd.extend(["--keywords"] + [k.strip() for k in keywords.split(",")])

    print(f"\n[Fetching] Keywords: {keywords or 'default'}, Min likes: {likes}, Count: {count}")
    subprocess.run(cmd, cwd=str(PROJECT_ROOT))


def fetch_by_user():
    """Fetch by user profile."""
    print("\n[Mode: User Profile]")

    url = input("User profile URL (e.g., https://www.douyin.com/user/xxxxx): ").strip()
    if not url:
        print("[Error] URL required")
        return

    likes = input("Min likes (default 100000): ").strip()
    likes = int(likes) if likes.isdigit() else 100000

    count = input("Download count (default 50): ").strip()
    count = int(count) if count.isdigit() else 50

    print(f"\n[Fetching] User: {url}, Min likes: {likes}, Count: {count}")

    cmd = [
        sys.executable,
        str(FETCH_SCRIPT),
        "--mode", "user",
        "--user-url", url,
        "--min-likes", str(likes),
        "--download-count", str(count),
    ]
    subprocess.run(cmd, cwd=str(PROJECT_ROOT))


def interactive_menu():
    print_header()
    print("[1] Setup Cookie (first time)")
    print("[2] Fetch by Keywords")
    print("[3] Fetch by User Profile")
    print("[4] Exit")
    print()

    choice = input("Select option: ").strip()

    if choice == "1":
        setup_cookie()
    elif choice == "2":
        fetch_by_keywords()
    elif choice == "3":
        fetch_by_user()
    elif choice == "4":
        print("[Exit]")
        return
    else:
        print("[Error] Invalid option")

    print()
    input("Press Enter to continue...")
    interactive_menu()


def main():
    parser = argparse.ArgumentParser(description="Claw 2.0")
    parser.add_argument("--setup", action="store_true", help="Setup cookie")
    parser.add_argument("--keywords", "-k", nargs="+", help="Keywords to search")
    parser.add_argument("--user-url", "-u", help="User profile URL")
    parser.add_argument("--min-likes", "-l", type=int, default=100000, help="Min likes threshold")
    parser.add_argument("--download-count", "-c", type=int, default=50, help="Max videos to download")
    args = parser.parse_args()

    if args.setup:
        print_header()
        setup_cookie()
    elif args.keywords:
        print_header()
        cmd = [
            sys.executable,
            str(FETCH_SCRIPT),
            "--mode", "search",
            "--min-likes", str(args.min_likes),
            "--download-count", str(args.download_count),
            "--keywords",
        ] + args.keywords
        subprocess.run(cmd, cwd=str(PROJECT_ROOT))
    elif args.user_url:
        print_header()
        cmd = [
            sys.executable,
            str(FETCH_SCRIPT),
            "--mode", "user",
            "--user-url", args.user_url,
            "--min-likes", str(args.min_likes),
            "--download-count", str(args.download_count),
        ]
        subprocess.run(cmd, cwd=str(PROJECT_ROOT))
    else:
        interactive_menu()


if __name__ == "__main__":
    main()
