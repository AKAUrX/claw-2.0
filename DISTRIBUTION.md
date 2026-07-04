# 爪子 2.0 外发打包说明

## 推荐方式

当前阶段建议发 **Windows 傻瓜化内测 ZIP**，不要先做 PyInstaller 单 exe。

原因很直接：项目依赖 Streamlit、Whisper、Torch、Playwright、FFmpeg、TikTokDownloader，单 exe 会非常大，而且浏览器、模型、FFmpeg 路径很容易在别人电脑上出问题。当前 ZIP 已经做到双击 `start.bat` 自动检测、自动安装、自动启动，更适合先验证真实需求。

## 外发包应该包含

- `claw*.py`
- `download_medium.py`
- `pyproject.toml`
- `uv.lock`
- `start.bat`
- `setup_user.bat`
- `claw_bootstrap.ps1`
- `.streamlit/`
- `prompts/`
- `TikTokDownloader/` 源码和 license
- `claw_settings.example.json`
- `产品说明书.md`

## 外发包必须排除

- `.venv/`
- `TikTokDownloader/.venv/`
- `TikTokDownloader/.git/`
- `TikTokDownloader/cookie.txt`
- `kimi_api_key.txt`
- `kimi_api_base.txt`
- `01_采集/videos/`
- `01_采集/raw_data/`
- `02_语音/audio/`
- `02_语音/text/`
- `02_语音/subtitles/`
- `03_输出/`
- `04_重构/`
- `debug_search.png`
- `claw_memory.md`
- `CLAW_DEV_GUIDE.md`
- `AI_REVIEW.md`
- `BUSINESS.md`
- `开发需求.md`
- `PROMPTS.md`
- `README.txt`
- `.claw/`
- `tools/downloads/`
- `tools/ffmpeg/`
- 任何你自己的截图、素材、历史 Excel、历史 Markdown

## 用户首次使用流程

1. 解压 ZIP。
2. 双击 `start.bat`。
3. 等待自动检测和安装环境。
4. 浏览器自动打开后，在界面里粘贴自己的抖音 Cookie。
5. 如要写入自己的 Obsidian 仓库，再修改 `claw_settings.json` 里的 `obsidian_dir`。

`setup_user.bat` 只作为备用入口，用于只安装环境、不启动应用。

## 发布风险

`TikTokDownloader` 使用 GPL-3.0。只要你把它一起打包分发，就要保留它的 license 和源码获取方式；如果做商业闭源分发，需要进一步确认 GPL 对整个组合应用的影响。

另外，抖音采集/下载存在平台规则风险。内测时建议明确：用户使用自己的 Cookie，自行确认内容授权和平台规则。

## 版本建议

短期：发内测 ZIP，收集 3-5 个真实用户反馈。

中期：把 Cookie、API Key、Obsidian 路径、FFmpeg 路径全部做成 GUI 配置项。

长期：如果要收费，优先做“安装器 + 配置向导 + 使用协议”，不要用现在的开发目录直接分发。
