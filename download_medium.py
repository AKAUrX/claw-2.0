# -*- coding: utf-8 -*-
"""
Download Whisper medium model with progress bar.
Run this script after turning on your proxy/node.
"""

import os
import sys
from pathlib import Path
from urllib.request import urlopen

MODEL_URL = "https://openaipublic.azureedge.net/main/whisper/models/345ae4da62f9b3d59415adc60127b97c714f32e89e936602e85993674d08dcb1/medium.pt"
CACHE_DIR = Path.home() / ".cache" / "whisper"
SAVE_PATH = CACHE_DIR / "medium.pt"


def format_size(size_bytes):
    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.2f} TB"


def download():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    if SAVE_PATH.exists():
        existing_size = SAVE_PATH.stat().st_size
        if existing_size > 1400 * 1024 * 1024:
            print(f"[Info] medium.pt already exists ({format_size(existing_size)}). No need to download.")
            return 0
        else:
            print(f"[Warn] Existing file is incomplete ({format_size(existing_size)}). Re-downloading...")
            SAVE_PATH.unlink()

    print(f"[Download] Whisper medium model")
    print(f"[URL] {MODEL_URL}")
    print(f"[Save] {SAVE_PATH}")
    print("-" * 60)

    try:
        with urlopen(MODEL_URL) as response:
            total = int(response.headers.get("Content-Length", 0))
            downloaded = 0
            chunk_size = 8192
            last_pct = -1

            with open(SAVE_PATH, "wb") as f:
                while True:
                    chunk = response.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)

                    if total > 0:
                        pct = int(downloaded * 100 / total)
                        if pct != last_pct:
                            last_pct = pct
                            bar = "█" * (pct // 2) + "-" * (50 - pct // 2)
                            sys.stdout.write(f"\r[{bar}] {pct}%  {format_size(downloaded)} / {format_size(total)}")
                            sys.stdout.flush()
                    else:
                        sys.stdout.write(f"\r[Downloading] {format_size(downloaded)} ...")
                        sys.stdout.flush()

            print()
            print("-" * 60)
            print(f"[Done] Saved to: {SAVE_PATH}")
            print(f"[Size] {format_size(SAVE_PATH.stat().st_size)}")
            return 0

    except Exception as e:
        print()
        print(f"[Error] Download failed: {e}")
        if SAVE_PATH.exists():
            SAVE_PATH.unlink()
        return 1


if __name__ == "__main__":
    sys.exit(download())
