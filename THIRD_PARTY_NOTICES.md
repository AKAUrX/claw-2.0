# Third-Party Notices

This project uses and/or integrates with third-party components.

## TikTokDownloader

The `TikTokDownloader/` directory contains source code from TikTokDownloader / DouK-Downloader and retains its license file at:

```text
TikTokDownloader/license
```

That license is GPL-3.0. Because this repository vendors and integrates that code, Claw 2.0 is released under GPL-3.0 as well.

## FFmpeg

FFmpeg is not bundled in the repository. The bootstrap script can download a portable FFmpeg build to the local `tools/` directory on the user's machine. Users should review FFmpeg's own license terms for their usage scenario.

## Python Dependencies

Python dependencies are listed in `pyproject.toml` and locked in `uv.lock`. They include Streamlit, Playwright, pandas, openai-whisper, and related packages. Each dependency keeps its own upstream license.
