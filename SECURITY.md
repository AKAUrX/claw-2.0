# Security Policy

## Sensitive Data

Do not commit or share:

- Douyin/TikTok cookies;
- API keys;
- generated videos, audio, transcripts, or Excel files that contain private data;
- `.claw/logs/` files before checking whether they contain local paths or error context;
- `claw_settings.json` if it contains private paths.

The repository `.gitignore` excludes common local secrets and generated data, but you should still review changes before committing.

## Reporting Issues

If you find a security issue, do not post secrets or exploit details in a public issue. Open a minimal issue describing the affected component and provide reproduction details without credentials.

## Local-First Design

Claw 2.0 stores cookies, API keys, videos, audio, transcripts, and outputs on the local machine. Users are responsible for protecting their own local environment.
