# -*- coding: utf-8 -*-
"""
Claw 2.0 - Streamlit GUI
汉化可视化操作界面
"""

import asyncio
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))

from claw_fetch import (
    DEFAULT_KEYWORDS,
    load_cookie,
    run_fetch,
)
from claw_extract import process_excel, process_single_row, process_videos_folder
from claw_analyze import batch_analyze
from claw_subtitle import TRANSCRIPT_MODES

PROJECT_ROOT = Path(__file__).parent.resolve()
TIKTOK_DIR = PROJECT_ROOT / "TikTokDownloader"
RAW_DATA_DIR = PROJECT_ROOT / "01_采集" / "raw_data"
VIDEO_DIR = PROJECT_ROOT / "01_采集" / "videos"
PHASE2_DIR = PROJECT_ROOT / "03_输出"
KIMI_KEY_FILE = PROJECT_ROOT / "kimi_api_key.txt"
KIMI_BASE_FILE = PROJECT_ROOT / "kimi_api_base.txt"

st.set_page_config(page_title="爪子 2.0", layout="wide", page_icon="🐾")

# --------------------------- custom CSS ---------------------------
st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #1f1f1f;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        font-size: 1rem;
        color: #666;
        margin-bottom: 2rem;
    }
    .step-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        padding: 1rem 1.5rem;
        border-radius: 12px;
        margin-bottom: 1rem;
        font-weight: 500;
    }
    .result-box {
        background: #f8f9fa;
        border-left: 4px solid #667eea;
        padding: 1rem;
        border-radius: 0 8px 8px 0;
        margin: 0.5rem 0;
    }
    .original-text {
        background: #fff3cd;
        border-left: 4px solid #ffc107;
        padding: 1rem;
        border-radius: 0 8px 8px 0;
        margin: 0.5rem 0;
        font-size: 0.95rem;
        line-height: 1.7;
    }
    .rewritten-text {
        background: #d1ecf1;
        border-left: 4px solid #17a2b8;
        padding: 1rem;
        border-radius: 0 8px 8px 0;
        margin: 0.5rem 0;
        font-size: 0.95rem;
        line-height: 1.7;
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }
    .stTabs [data-baseweb="tab"] {
        height: 40px;
        padding-left: 16px;
        padding-right: 16px;
        border-radius: 8px 8px 0 0;
        font-weight: 500;
    }
</style>
""", unsafe_allow_html=True)


def run_async(coro):
    """Run an async coroutine in a fresh event loop (for Streamlit)."""
    import sys
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def normalize_cookie(raw: str) -> str:
    """Support both Header String and Cookie-Editor JSON export."""
    raw = raw.strip()
    if raw.startswith("["):
        try:
            import json
            items = json.loads(raw)
            pairs = [f"{i['name']}={i['value']}" for i in items if "name" in i and "value" in i]
            return "; ".join(pairs)
        except Exception:
            return raw
    return raw


def save_cookie(raw: str):
    cookie = normalize_cookie(raw)
    cookie_file = TIKTOK_DIR / "cookie.txt"
    cookie_file.write_text(cookie, encoding="utf-8")
    return cookie


def list_excel_files():
    if not RAW_DATA_DIR.exists():
        return []
    files = sorted(RAW_DATA_DIR.glob("*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files


def list_phase2_excel_files():
    if not PHASE2_DIR.exists():
        return []
    files = sorted(PHASE2_DIR.glob("*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files


def list_analysis_files():
    analysis_dir = PROJECT_ROOT / "04_重构"
    if not analysis_dir.exists():
        return []
    files = sorted(analysis_dir.glob("analysis_*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files


def load_kimi_key() -> str:
    if KIMI_KEY_FILE.exists():
        return KIMI_KEY_FILE.read_text(encoding="utf-8").strip()
    return ""


def save_kimi_key(raw: str):
    KIMI_KEY_FILE.write_text(raw.strip(), encoding="utf-8")


def load_kimi_base() -> str:
    if KIMI_BASE_FILE.exists():
        return KIMI_BASE_FILE.read_text(encoding="utf-8").strip()
    return "https://api.moonshot.cn/v1"


def save_kimi_base(raw: str):
    KIMI_BASE_FILE.write_text(raw.strip(), encoding="utf-8")


def main():
    st.sidebar.title("🐾 爪子 2.0")
    st.sidebar.caption("全自动爆款内容采集系统")
    st.sidebar.divider()

    cookie = load_cookie()
    if cookie:
        st.sidebar.success("Cookie 已配置")
        st.sidebar.caption(f"长度: {len(cookie)} 字符")
    else:
        st.sidebar.error("Cookie 未配置")
        st.sidebar.caption("请先前往「配置 Cookie」页面粘贴")

    st.sidebar.divider()
    st.sidebar.info(f"项目目录:\n{PROJECT_ROOT}")

    st.markdown('<div class="main-header">🐾 爪子 2.0</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">全自动爆款内容采集系统 — 采集 · 提取 · 拆解 · 重写</div>', unsafe_allow_html=True)

    # 流程指引
    st.markdown("""
    <div style="display: flex; gap: 10px; margin-bottom: 20px;">
        <div style="flex: 1; background: #f0f2f6; padding: 12px; border-radius: 10px; text-align: center; border-top: 3px solid #ff6b6b;">
            <div style="font-size: 1.3rem;">1️⃣</div>
            <div style="font-weight: 600; font-size: 0.9rem;">配置 Cookie</div>
        </div>
        <div style="flex: 1; background: #f0f2f6; padding: 12px; border-radius: 10px; text-align: center; border-top: 3px solid #feca57;">
            <div style="font-size: 1.3rem;">2️⃣</div>
            <div style="font-weight: 600; font-size: 0.9rem;">采集视频</div>
        </div>
        <div style="flex: 1; background: #f0f2f6; padding: 12px; border-radius: 10px; text-align: center; border-top: 3px solid #48dbfb;">
            <div style="font-size: 1.3rem;">3️⃣</div>
            <div style="font-weight: 600; font-size: 0.9rem;">提取文案</div>
        </div>
        <div style="flex: 1; background: #f0f2f6; padding: 12px; border-radius: 10px; text-align: center; border-top: 3px solid #1dd1a1;">
            <div style="font-size: 1.3rem;">4️⃣</div>
            <div style="font-weight: 600; font-size: 0.9rem;">AI 拆解重写</div>
        </div>
        <div style="flex: 1; background: #f0f2f6; padding: 12px; border-radius: 10px; text-align: center; border-top: 3px solid #5f27cd;">
            <div style="font-size: 1.3rem;">5️⃣</div>
            <div style="font-weight: 600; font-size: 0.9rem;">结果导出</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    tab_cookie, tab_search, tab_user, tab_single, tab_extract, tab_results, tab_rewrite = st.tabs(
        ["🔑 配置 Cookie", "🔍 关键词采集", "👤 博主主页采集", "⚡ 单作品提取", "📝 文案提取", "📊 结果查看", "🤖 文案重构"]
    )

    # ------------------ Tab 1: Cookie ------------------
    with tab_cookie:
        st.subheader("抖音 Cookie 配置")
        st.markdown(
            """
            **获取方式：**
            1. 用 Chrome 登录 [https://www.douyin.com/](https://www.douyin.com/)
            2. 安装 Cookie-Editor 插件
            3. 点击 Export → 选择 **Header String** → Copy
            4. 把整段内容粘贴到下方文本框，点击保存
            """
        )
        cookie_input = st.text_area(
            "粘贴 Cookie",
            value=cookie,
            height=200,
            placeholder="odin_tt=xxx; sessionid_ss=yyy; ...",
        )
        if st.button("保存 Cookie", type="primary"):
            if cookie_input.strip():
                save_cookie(cookie_input.strip())
                st.success("Cookie 保存成功！请切换到采集页面开始使用。")
                st.rerun()
            else:
                st.error("Cookie 内容为空")

    # ------------------ Tab 2: Search ------------------
    with tab_search:
        st.subheader("按关键词采集")
        st.markdown("输入关键词，系统自动采集抖音高赞视频并下载到本地。")

        keywords_str = st.text_input(
            "关键词",
            value="认知, 商业",
            help="多个关键词用英文逗号分隔",
        )
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            min_likes = st.slider("点赞阈值", min_value=0, max_value=500000, value=100000, step=5000)
        with col2:
            download_count = st.slider("下载数量", min_value=1, max_value=300, value=50, step=1)
        with col3:
            sort_type = st.selectbox(
                "排序方式",
                options=[(1, "最多点赞"), (0, "综合排序"), (2, "最新发布")],
                format_func=lambda x: x[1],
                index=0,
            )[0]
        with col4:
            quality = st.selectbox(
                "视频清晰度",
                options=[("hd", "高清无水印"), ("sd", "标清无水印"), ("watermark", "有水印备用")],
                format_func=lambda x: x[1],
                index=0,
                help="标清文件更小、下载更快；有水印备用稳定性更高",
            )[0]

        if st.button("开始采集（关键词模式）", type="primary"):
            if not cookie:
                st.error("Cookie 未配置，请先前往「配置 Cookie」页面设置")
            else:
                keywords = [k.strip() for k in keywords_str.split(",") if k.strip()]
                if not keywords:
                    st.error("关键词不能为空")
                else:
                    log_container = st.empty()
                    logs = []

                    def log(msg: str):
                        # 下载进度动态替换，避免刷屏
                        if "[Download]" in msg and "MB" in msg and "[Download Done]" not in msg and "[Download Error]" not in msg:
                            key = msg.split("  ", 1)[0].strip()
                            replaced = False
                            for i in range(len(logs) - 1, -1, -1):
                                if logs[i].strip().startswith(key):
                                    logs[i] = msg
                                    replaced = True
                                    break
                            if not replaced:
                                logs.append(msg)
                        else:
                            logs.append(msg)
                        log_container.code("\n".join(logs), language="bash")

                    with st.spinner("正在采集数据，请稍候..."):
                        try:
                            result = run_async(
                                run_fetch(
                                    mode="search",
                                    min_likes=min_likes,
                                    download_count=download_count,
                                    keywords=keywords,
                                    sort_type=sort_type,
                                    quality=quality,
                                    log=log,
                                )
                            )
                            if result:
                                excel_path, df = result
                                st.success(f"采集完成！Excel 已保存: {excel_path.name}")
                                st.dataframe(df, use_container_width=True)
                            else:
                                st.warning("未找到符合条件的数据")
                        except Exception as e:
                            st.error(f"采集出错: {e}")

    # ------------------ Tab 3: User ------------------
    with tab_user:
        st.subheader("按博主主页采集")
        st.markdown("输入抖音博主主页链接，采集该博主的高赞视频。")

        user_url = st.text_input(
            "博主主页链接",
            value="",
            placeholder="https://www.douyin.com/user/xxxxx",
        )
        col1, col2, col3 = st.columns(3)
        with col1:
            min_likes_u = st.slider("点赞阈值", min_value=0, max_value=500000, value=100000, step=5000, key="user_likes")
        with col2:
            download_count_u = st.slider("下载数量", min_value=1, max_value=300, value=50, step=1, key="user_count")
        with col3:
            quality_u = st.selectbox(
                "视频清晰度",
                options=[("hd", "高清无水印"), ("sd", "标清无水印"), ("watermark", "有水印备用")],
                format_func=lambda x: x[1],
                index=0,
                key="user_quality",
                help="标清文件更小、下载更快；有水印备用稳定性更高",
            )[0]

        if st.button("开始采集（博主模式）", type="primary"):
            if not cookie:
                st.error("Cookie 未配置，请先前往「配置 Cookie」页面设置")
            elif not user_url.strip():
                st.error("博主主页链接不能为空")
            else:
                log_container = st.empty()
                logs = []

                def log_u(msg: str):
                    if "[Download]" in msg and "MB" in msg and "[Download Done]" not in msg and "[Download Error]" not in msg:
                        key = msg.split("  ", 1)[0].strip()
                        replaced = False
                        for i in range(len(logs) - 1, -1, -1):
                            if logs[i].strip().startswith(key):
                                logs[i] = msg
                                replaced = True
                                break
                        if not replaced:
                            logs.append(msg)
                    else:
                        logs.append(msg)
                    log_container.code("\n".join(logs), language="bash")

                with st.spinner("正在采集数据，请稍候..."):
                    try:
                        result = run_async(
                            run_fetch(
                                mode="user",
                                min_likes=min_likes_u,
                                download_count=download_count_u,
                                user_url=user_url.strip(),
                                quality=quality_u,
                                log=log_u,
                            )
                        )
                        if result:
                            excel_path, df = result
                            st.success(f"采集完成！Excel 已保存: {excel_path.name}")
                            st.dataframe(df, use_container_width=True)
                        else:
                            st.warning("未找到符合条件的数据")
                    except Exception as e:
                        st.error(f"采集出错: {e}")

    # ------------------ Tab 4: Single Work ------------------
    with tab_single:
        st.subheader("单作品一键提取")
        st.markdown("粘贴一个抖音作品链接，可选下载视频，提取文案后按老版本格式写入 Obsidian。")

        work_url = st.text_area(
            "抖音作品链接 / 分享口令",
            value="",
            height=90,
            placeholder="粘贴 https://www.douyin.com/video/... 或 v.douyin.com 分享链接",
        )

        col_s1, col_s2, col_s3 = st.columns(3)
        with col_s1:
            single_download = st.checkbox(
                "下载视频用于转写兜底",
                value=True,
                help="如果接口没有可用文案，必须下载视频后才能用 Whisper 转写。",
            )
        with col_s2:
            single_quality = st.selectbox(
                "视频清晰度",
                options=[("hd", "高清无水印"), ("sd", "标清无水印"), ("watermark", "有水印备用")],
                format_func=lambda x: x[1],
                index=0,
                key="single_quality",
            )[0]
        with col_s3:
            single_force = st.checkbox(
                "强制重跑",
                value=False,
                help="忽略已有缓存，重新提取并覆盖。",
                key="single_force",
            )

        col_s4, col_s5, col_s6 = st.columns(3)
        with col_s4:
            single_mode = st.selectbox(
                "文案提取策略",
                options=list(TRANSCRIPT_MODES.items()),
                format_func=lambda x: x[1],
                index=0,
                key="single_mode",
            )[0]
        with col_s5:
            single_whisper_model = st.selectbox(
                "Whisper 模型",
                options=[("base", "base（加载快）"), ("medium", "medium（更准，更慢）")],
                format_func=lambda x: x[1],
                index=0,
                key="single_whisper",
            )[0]
        with col_s6:
            single_ocr = st.checkbox(
                "启用 OCR 辅助",
                value=False,
                help="需要 rapidocr_onnxruntime 和 opencv-python；未安装时会自动跳过。",
                key="single_ocr",
            )

        if st.button("开始单作品提取", type="primary"):
            if not cookie:
                st.error("Cookie 未配置，请先前往「配置 Cookie」页面设置")
            elif not work_url.strip():
                st.error("作品链接不能为空")
            else:
                log_container = st.empty()
                progress_bar = st.progress(0, text="准备获取作品信息...")
                logs = []

                def log_s(msg: str):
                    if "[Download]" in msg and "MB" in msg and "[Download Done]" not in msg and "[Download Error]" not in msg:
                        key = msg.split("  ", 1)[0].strip()
                        replaced = False
                        for i in range(len(logs) - 1, -1, -1):
                            if logs[i].strip().startswith(key):
                                logs[i] = msg
                                replaced = True
                                break
                        if not replaced:
                            logs.append(msg)
                    else:
                        logs.append(msg)
                    log_container.code("\n".join(logs), language="bash")

                try:
                    with st.spinner("正在获取作品信息..."):
                        result = run_async(
                            run_fetch(
                                mode="single",
                                min_likes=0,
                                download_count=1,
                                work_url=work_url.strip(),
                                download=single_download,
                                quality=single_quality,
                                log=log_s,
                            )
                        )
                    if not result:
                        progress_bar.progress(1.0, text="未获取到作品")
                        st.warning("未获取到作品信息")
                    else:
                        excel_path, df_single, info = result
                        progress_bar.progress(0.45, text="作品信息已获取，准备提取文案...")

                        model = None
                        need_model = single_download and single_mode in ("smart", "asr", "asr_ocr")
                        if need_model:
                            with st.spinner("正在加载 Whisper 模型，请稍候..."):
                                import whisper

                                model = run_async(asyncio.to_thread(whisper.load_model, single_whisper_model))

                        updated = run_async(
                            process_single_row(
                                info,
                                model=model,
                                log=log_s,
                                force_reprocess=single_force,
                                extraction_mode=single_mode,
                                enable_ocr=single_ocr,
                            )
                        )
                        progress_bar.progress(1.0, text="单作品提取完成")
                        if updated.get("md_path"):
                            st.success("已按老版本格式生成本地 MD 和 Obsidian 笔记")
                        else:
                            st.warning("处理完成，但没有生成文案文件，请查看日志。")
                        st.caption(f"单作品采集 Excel: {excel_path.name}")
                        st.dataframe(pd.DataFrame([updated]), use_container_width=True)
                except Exception as e:
                    progress_bar.progress(1.0, text="出错")
                    st.error(f"单作品提取出错: {e}")

    # ------------------ Tab 4: Extract ------------------
    with tab_extract:
        st.subheader("文案提取")
        st.markdown("字幕优先；没有可用字幕时再用 FFmpeg + Whisper 本地转文字。Obsidian 仍按老版本扁平笔记输出。")

        whisper_model = st.selectbox(
            "Whisper 模型",
            options=[("base", "base（加载快，精度中等）"), ("medium", "medium（加载慢，精度更高）")],
            format_func=lambda x: x[1],
            index=0,
            help="base 模型约 140MB，medium 模型约 1.4GB。外出网络不佳时建议选 base。",
        )[0]

        force_reprocess = st.checkbox(
            "强制重新提取（忽略已有缓存，用当前模型覆盖重跑）",
            value=False,
            help="勾选后即使之前已转写过，也会重新提取并覆盖旧结果",
        )

        col_m1, col_m2 = st.columns(2)
        with col_m1:
            extraction_mode = st.selectbox(
                "文案提取策略",
                options=list(TRANSCRIPT_MODES.items()),
                format_func=lambda x: x[1],
                index=0,
                help="智能优先会先找接口/内嵌字幕，失败后再走 Whisper。",
            )[0]
        with col_m2:
            enable_ocr = st.checkbox(
                "启用 OCR 辅助",
                value=False,
                help="OCR 只作为画面文字补充；未安装 rapidocr_onnxruntime/opencv-python 时会自动跳过。",
            )

        sub_tab_excel, sub_tab_all = st.tabs(["按 Excel 批次处理", "扫描全部视频"])

        with sub_tab_excel:
            excel_files = list_excel_files()
            if not excel_files:
                st.info("暂无 Excel 文件，请先执行一次采集任务")
            else:
                selected_excel = st.selectbox(
                    "选择要处理的 Excel 批次",
                    options=excel_files,
                    format_func=lambda p: f"{p.name}  ({pd.to_datetime(p.stat().st_mtime, unit='s').strftime('%Y-%m-%d %H:%M:%S')})",
                )
                if selected_excel:
                    try:
                        preview_df = pd.read_excel(selected_excel)
                        st.caption(f"该批次共 {len(preview_df)} 条记录")
                    except Exception:
                        pass

                if st.button("开始提取（按Excel）", type="primary"):
                    if not selected_excel:
                        st.error("请先选择一个 Excel 文件")
                    else:
                        log_container = st.empty()
                        progress_bar = st.progress(0, text="准备中...")
                        logs = []

                        def log_e(msg: str):
                            if "[Download]" in msg and "MB" in msg and "[Download Done]" not in msg and "[Download Error]" not in msg:
                                key = msg.split("  ", 1)[0].strip()
                                replaced = False
                                for i in range(len(logs) - 1, -1, -1):
                                    if logs[i].strip().startswith(key):
                                        logs[i] = msg
                                        replaced = True
                                        break
                                if not replaced:
                                    logs.append(msg)
                            else:
                                logs.append(msg)
                            log_container.code("\n".join(logs), language="bash")

                        def progress_callback(current, total, message):
                            if total > 0:
                                pct = min(float(current) / float(total), 1.0)
                                progress_bar.progress(pct, text=f"{message} ({current}/{total})")
                            else:
                                progress_bar.progress(0, text=message)

                        model = None
                        if extraction_mode != "subtitle_only":
                            with st.spinner("正在加载 Whisper 模型，请稍候..."):
                                try:
                                    import whisper

                                    model = run_async(asyncio.to_thread(whisper.load_model, whisper_model))
                                except Exception as e:
                                    st.error(f"Whisper 模型加载失败: {e}")
                                    raise

                        progress_bar.progress(0, text="开始提取文案...")
                        if model is not None and whisper_model == "medium":
                            log_e("[提示] 当前使用 medium 模型，在 CPU 上转写一条视频可能需要 3~8 分钟，请耐心等待，不是卡死。")
                        try:
                            result = run_async(
                                process_excel(
                                    selected_excel,
                                    model,
                                    log=log_e,
                                    progress_callback=progress_callback,
                                    force_reprocess=force_reprocess,
                                    extraction_mode=extraction_mode,
                                    enable_ocr=enable_ocr,
                                )
                            )
                            progress_bar.progress(1.0, text="提取完成")
                            if result:
                                st.success(f"提取完成！最终 Excel: {result.name}")
                            else:
                                st.warning("未生成输出文件")
                        except Exception as e:
                            st.error(f"提取出错: {e}")

        with sub_tab_all:
            video_dir = PROJECT_ROOT / "01_采集" / "videos"
            mp4_count = len(list(video_dir.glob("*.mp4"))) if video_dir.exists() else 0
            st.caption(f"当前 videos 文件夹共有 {mp4_count} 个 MP4 文件")

            if st.button("扫描并提取全部视频", type="primary"):
                if mp4_count == 0:
                    st.error("videos 文件夹为空")
                else:
                    log_container = st.empty()
                    progress_bar = st.progress(0, text="准备中...")
                    logs = []

                    def log_a(msg: str):
                        logs.append(msg)
                        log_container.code("\n".join(logs), language="bash")

                    def progress_callback(current, total, message):
                        if total > 0:
                            pct = min(float(current) / float(total), 1.0)
                            progress_bar.progress(pct, text=f"{message} ({current}/{total})")
                        else:
                            progress_bar.progress(0, text=message)

                    model = None
                    if extraction_mode != "subtitle_only":
                        with st.spinner("正在加载 Whisper 模型，请稍候..."):
                            try:
                                import whisper

                                model = run_async(asyncio.to_thread(whisper.load_model, whisper_model))
                            except Exception as e:
                                st.error(f"Whisper 模型加载失败: {e}")
                                raise

                    progress_bar.progress(0, text="开始提取文案...")
                    if model is not None and whisper_model == "medium":
                        log_a("[提示] 当前使用 medium 模型，在 CPU 上转写一条视频可能需要 3~8 分钟，请耐心等待，不是卡死。")
                    try:
                        result = run_async(
                            process_videos_folder(
                                model,
                                log=log_a,
                                progress_callback=progress_callback,
                                force_reprocess=force_reprocess,
                                extraction_mode=extraction_mode,
                                enable_ocr=enable_ocr,
                            )
                        )
                        progress_bar.progress(1.0, text="提取完成")
                        if result:
                            st.success(f"提取完成！最终 Excel: {result.name}")
                        else:
                            st.warning("未生成输出文件")
                    except Exception as e:
                        st.error(f"提取出错: {e}")

    # ------------------ Tab 5: Results ------------------
    with tab_results:
        st.subheader("采集结果查看")
        excel_files = list_excel_files()
        if not excel_files:
            st.info("暂无采集结果，请先执行一次采集任务")
        else:
            st.caption(f"共找到 {len(excel_files)} 个结果文件")
            selected = st.selectbox(
                "选择要查看的 Excel 文件",
                options=excel_files,
                format_func=lambda p: f"{p.name}  ({pd.to_datetime(p.stat().st_mtime, unit='s').strftime('%Y-%m-%d %H:%M:%S')})",
            )
            if selected:
                try:
                    df = pd.read_excel(selected)
                    st.dataframe(df, use_container_width=True)
                    st.download_button(
                        label="下载该 Excel",
                        data=selected.read_bytes(),
                        file_name=selected.name,
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                except Exception as e:
                    st.error(f"读取文件失败: {e}")

    # ------------------ Tab 6: Rewrite ------------------
    with tab_rewrite:
        st.subheader("🤖 AI 文案重构")
        st.markdown("调用大模型对爆款文案进行拆解分析，并按策略重写。一次调用同时完成拆解+重写。")

        # 固定 API 配置（硅基流动 + DeepSeek-V3）
        FIXED_BASE_URL = "https://api.siliconflow.cn/v1"
        FIXED_MODEL = "deepseek-ai/DeepSeek-V3"

        with st.container():
            st.markdown("""
            <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 16px 20px; border-radius: 12px; margin-bottom: 20px;">
                <div style="font-weight: 600; font-size: 1.1rem; margin-bottom: 6px;">⚡ 当前 API 配置</div>
                <div style="font-size: 0.9rem; opacity: 0.95;">供应商：硅基流动 (SiliconFlow) · 模型：DeepSeek-V3 (671B 满血版)</div>
            </div>
            """, unsafe_allow_html=True)

            kimi_key = load_kimi_key()
            key_input = st.text_input(
                "API Key",
                value=kimi_key,
                type="password",
                placeholder="sk-xxxxxxxx",
                help="请粘贴硅基流动的 API Key",
            )
            if st.button("保存 API Key", type="secondary"):
                if key_input.strip():
                    save_kimi_key(key_input.strip())
                    st.success("API Key 已保存")
                    st.rerun()
                else:
                    st.error("API Key 不能为空")

        st.divider()

        phase2_files = list_phase2_excel_files()
        if not phase2_files:
            st.info("暂无 Phase 2 输出文件，请先完成文案提取")
        else:
            selected_phase2 = st.selectbox(
                "选择要处理的 Excel",
                options=phase2_files,
                format_func=lambda p: f"{p.name}  ({pd.to_datetime(p.stat().st_mtime, unit='s').strftime('%Y-%m-%d %H:%M:%S')})",
                key="rewrite_excel",
            )

            strategy = st.selectbox(
                "重写策略",
                options=["换案例重写", "换角度重写"],
                index=0,
                key="strategy",
            )

            sub_option = ""
            if strategy == "换角度重写":
                sub_option = st.selectbox(
                    "切换角度",
                    options=["商业", "认知", "情感"],
                    index=0,
                    key="angle",
                )

            st.caption("单条约 20~40 秒（含 5 秒冷却间隔）。API 繁忙时自动重试。")
            if st.button("拆解重写", type="primary"):
                if not key_input.strip():
                    st.error("请先填写并保存 API Key")
                elif not selected_phase2:
                    st.error("请选择一个 Excel 文件")
                else:
                    log_container = st.empty()
                    progress_bar = st.progress(0, text="准备中...")
                    logs = []

                    def log_r(msg: str):
                        logs.append(msg)
                        log_container.code("\n".join(logs), language="bash")

                    def progress_callback(current, total, message):
                        if total > 0:
                            pct = min(float(current) / float(total), 1.0)
                            progress_bar.progress(pct, text=f"{message} ({current}/{total})")
                        else:
                            progress_bar.progress(0, text=message)

                    try:
                        with st.spinner("正在调用 API，请耐心等待，不要刷新页面..."):
                            result = run_async(
                                batch_analyze(
                                    selected_phase2,
                                    api_key=key_input.strip(),
                                    strategy=strategy,
                                    sub_option=sub_option,
                                    model=FIXED_MODEL,
                                    base_url=FIXED_BASE_URL,
                                    log=log_r,
                                    progress_callback=progress_callback,
                                )
                            )
                        progress_bar.progress(1.0, text="完成")
                        if result:
                            st.success(f"✅ 拆解重写完成！Excel 已保存: {result.name}")

                            # ------------------ 结果预览 ------------------
                            st.divider()
                            st.markdown("### 📋 重写结果对比")
                            try:
                                df_original = pd.read_excel(selected_phase2)
                                df_result = pd.read_excel(result)
                                # Merge on title
                                df_merged = pd.merge(
                                    df_original[["title", "whisper_text"]],
                                    df_result[["title", "rewritten"]],
                                    on="title",
                                    how="inner",
                                )
                                for idx, row in df_merged.iterrows():
                                    title = str(row.get("title", ""))[:40]
                                    original = str(row.get("whisper_text", "")).strip()
                                    rewritten = str(row.get("rewritten", "")).strip()
                                    if not original and not rewritten:
                                        continue
                                    with st.expander(f"📝 {title}", expanded=(idx == 0)):
                                        col1, col2 = st.columns(2)
                                        with col1:
                                            st.markdown("**🎯 原文案**")
                                            st.markdown(f'<div class="original-text">{original or "（无原文案）"}</div>', unsafe_allow_html=True)
                                        with col2:
                                            st.markdown("**✨ 重写文案**")
                                            st.markdown(f'<div class="rewritten-text">{rewritten or "（重写失败）"}</div>', unsafe_allow_html=True)
                            except Exception as e:
                                st.warning(f"结果预览加载失败: {e}")
                        else:
                            st.warning("未生成输出文件")
                    except Exception as e:
                        st.error(f"拆解重写出错: {e}")

        # -------- Prompt 编辑器 --------
        st.divider()
        with st.expander("Prompt 调试与编辑（高级）"):
            st.markdown("""
            系统默认使用 `prompts/analyze.txt` 作为拆解+重写的提示词模板。
            你可以在这里修改提示词，实时保存到文件。如果文件损坏或占位符缺失，系统会自动回退到内置默认版本。
            """)
            prompt_path = PROJECT_ROOT / "prompts" / "analyze.txt"
            current_prompt = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else ""
            prompt_editor = st.text_area(
                "编辑 prompts/analyze.txt",
                value=current_prompt,
                height=400,
            )
            col_p1, col_p2 = st.columns(2)
            with col_p1:
                if st.button("保存 Prompt", type="secondary"):
                    try:
                        prompt_path.write_text(prompt_editor, encoding="utf-8")
                        st.success("Prompt 已保存到 prompts/analyze.txt")
                    except Exception as e:
                        st.error(f"保存失败: {e}")
            with col_p2:
                if st.button("恢复默认 Prompt", type="secondary"):
                    if prompt_path.exists():
                        prompt_path.unlink()
                    st.success("已删除自定义 prompt，下次调用将使用内置默认版本")
                    st.rerun()

            st.caption("""
            **必需占位符**（必须保留在 prompt 中，否则系统会报错）：
            - `{title}` — 视频标题
            - `{script}` — 原文案
            - `{strategy}` — 重写策略名
            - `{strategy_desc}` — 策略详细说明
            """)


if __name__ == "__main__":
    main()
