# 爪子 2.0 — 爆款内容 AI 工作流

> 一个跑在你电脑上的抖音爆款采集 + AI 重写工具。三步完成：采集爆款 → 提取文案 → AI 拆解重写。

---

## 它能做什么

**输入**：一个抖音关键词或博主主页  
**输出**：带拆解报告的 AI 重写文案，可直接拍视频

全流程自动化，数据存在本地，无需上传云端。

---

## 三步工作流

### Phase 1：采集爆款
- 关键词搜索或博主主页采集
- 单作品链接一键提取
- 自动按点赞数筛选（默认 ≥10 万赞）
- 视频自动下载，命名规范：`作者_点赞W_标题.mp4`
- 输出 Excel 汇总表

### Phase 2：提取文案
- 优先抓取视频自带字幕；无字幕时再用 FFmpeg + Whisper 语音转文字
- 支持 `base` / `medium` 模型切换
- 自动打标签（商业 / 认知 / 成长 / 情感 等 7 类）
- 输出：Markdown + 纯文本 + Obsidian 知识库

### Phase 3：AI 拆解 + 重写
- 调用 DeepSeek-V3（硅基流动）单条深度分析
- 拆解维度：核心观点 / 钩子 / 逻辑骨架 / 情绪曲线 / 金句 / 目标人群
- **两种重写策略**：
  - **换案例重写**：保留原文语气、结构、节奏，只换案例/故事/数据
  - **换角度重写**：保留所有案例，用新视角重新解读
- 输出：完整 Markdown 拆解报告 + 纯文案 `.txt` + Excel 汇总 + 自动追加到 Obsidian

---

## 核心亮点

| 亮点 | 说明 |
|------|------|
| **全本地运行** | 视频、音频、文案全存在本地硬盘，隐私安全 |
| **零代码操作** | Streamlit 网页界面，双击 `start.bat` 即用 |
| **增量处理** | Phase 2 自动跳过已转写视频，不重复劳动 |
| **结果可预览** | GUI 内原文 / 重写文案左右对比，即时审阅 |
| **Obsidian 联动** | 自动写入 Obsidian 知识库，沉淀为长期资产 |
| **提示词外置** | `prompts/analyze.txt` 可随时调整，无需改代码 |

---

## 技术栈

| 层级 | 技术 |
|------|------|
| 采集 | TikTokDownloader + Playwright（API 拦截） |
| 音频 | FFmpeg |
| 转写 | OpenAI Whisper（本地） |
| AI 模型 | DeepSeek-V3 671B 满血版（硅基流动 API） |
| GUI | Streamlit |
| 数据 | pandas + Excel / Markdown |

---

## 快速开始

### 1. 环境准备
- Windows 10/11
- 首次安装需要联网
- 建议硬盘预留 5GB 以上
- 文案重构功能需要硅基流动 / Moonshot 等兼容 OpenAI 接口的 API Key

### 2. 启动

双击 `start.bat`。

第一次运行会自动检测并安装：

- uv
- Python 3.12
- 项目依赖
- Playwright Chromium
- FFmpeg 便携版

安装完成后会自动打开浏览器。

`setup_user.bat` 是备用入口，只安装环境，不启动应用。

### 3. 使用
1. **配置 Cookie** → 粘贴抖音 Cookie
2. **单作品提取** → 粘贴一个抖音链接，先测通流程
3. **采集视频** → 输入关键词或博主链接
4. **文案提取** → 选择 Excel 批次，点击开始
5. **AI 重写** → 选择策略，等待完成，在 GUI 内预览结果

详细说明见 `产品说明书.md`。

---

## 输出示例

**Phase 3 单条输出结构**：

```markdown
---
title: 激励效应：如何用一个公式，让身边的人疯狂主动
author: 认知便利店M!
likes: 27.6W
strategy: 换角度重写（商业）
core_insight: 商业激励的本质是激活人的内在驱动力
hook: 用反常识商业案例制造认知冲突，打破常规认知
skeleton: 指出传统激励失效→揭示心理学原理→提出商业激励公式→拆解三变量→总结商业价值
emotion_curve: 困惑→惊讶→好奇→认同→振奋
target_audience: 创业者/管理者+团队没活力+想要自驱型团队
---

# 金句
- 奖金发到第十次就变成了应得的底薪
- 人不是被鞭子驱赶的牲口，而是寻找意义的光

# 重写文案
你的团队是不是给钱都不动了？看看星巴克为什么宁愿给店长股份也不加薪...
```

---

## 项目结构

```
爪子2.0/
├── claw_gui.py           # Streamlit 界面（主入口）
├── claw_fetch.py         # Phase 1：采集 + 下载 + Excel
├── claw_extract.py       # Phase 2：FFmpeg + Whisper + 输出
├── claw_analyze.py       # Phase 3：AI 拆解 + 重写
├── claw_search_playwright.py  # Playwright 搜索拦截
├── prompts/
│   └── analyze.txt       # 外部提示词（可热更新）
├── 01_采集/              # 视频 + 原始 Excel
├── 02_语音/              # 音频 + 原始文字
├── 03_输出/              # Markdown / TXT / Obsidian
├── 04_重构/              # AI 拆解报告 + 重写文案 + 汇总 Excel
└── TikTokDownloader/     # 底层采集引擎（零侵入）
```

---

## 注意事项

- **Cookie 有效期**：抖音 Cookie 约 1~2 周过期，过期后需重新粘贴
- **Whisper 模型**：首次使用会自动下载模型；`medium` 约 1.4GB，建议先用 `base` 测通流程
- **API 消耗**：Phase 3 每条视频约消耗 2K~4K tokens，按硅基流动计费
- **BAT 文件**：`start.bat` 为纯 ASCII 编码，勿用记事本直接编辑中文
- **安装日志**：自动安装日志保存在 `.claw/logs/`
- **外发打包**：运行 `powershell -ExecutionPolicy Bypass -File packaging\make_release.ps1` 生成干净 ZIP

---

## 许可

本项目以 GPL-3.0 开源，详见 `LICENSE`。

仅供个人学习研究使用。请遵守抖音平台规则、版权规则及相关法律法规。使用前请阅读 `DISCLAIMER.md`、`SECURITY.md` 和 `THIRD_PARTY_NOTICES.md`。
