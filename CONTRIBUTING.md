# Contributing

Thanks for considering contributing.

Before opening a pull request:

1. Do not include cookies, API keys, generated videos, audio, transcripts, Excel files, or personal Obsidian data.
2. Keep Windows `.bat` files ASCII-only to avoid double-click encoding issues.
3. Avoid modifying `TikTokDownloader/` unless the change is specifically about the vendored integration.
4. Prefer small, focused changes with clear testing notes.
5. Run a basic syntax check:

```bash
uv run python -m py_compile claw_config.py claw_subtitle.py claw_extract.py claw_fetch.py claw_gui.py claw_analyze.py
```

If the change affects packaging, also run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\make_release.ps1
```
