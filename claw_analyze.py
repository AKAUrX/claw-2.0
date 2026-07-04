# -*- coding: utf-8 -*-
"""
Claw 2.0 Phase 3: AI 拆解 + 文案重构 (KIMI API) — 一体化版本
"""

import asyncio
import json
import time
from datetime import datetime
from pathlib import Path

import httpx
import pandas as pd

from claw_extract import _sanitize_filename, _format_likes_wan, OBSIDIAN_DIR

DEFAULT_MODEL = "deepseek-ai/DeepSeek-V3"
DEFAULT_BASE_URL = "https://api.siliconflow.cn/v1"

PROJECT_ROOT = Path(__file__).parent.resolve()
REWRITE_DIR = PROJECT_ROOT / "04_重构"
REWRITE_MD_DIR = REWRITE_DIR / "md"
REWRITE_TXT_DIR = REWRITE_DIR / "txt"
PROMPT_DIR = PROJECT_ROOT / "prompts"

for d in (REWRITE_DIR, REWRITE_MD_DIR, REWRITE_TXT_DIR, PROMPT_DIR):
    d.mkdir(parents=True, exist_ok=True)


# --------------------------- prompt loader ---------------------------

def _load_prompt(name: str) -> str:
    path = PROMPT_DIR / f"{name}.txt"
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""


_REQUIRED_PLACEHOLDERS = {"{title}", "{script}", "{strategy}", "{strategy_desc}"}


def _validate_prompt(tmpl: str) -> list[str]:
    """Return list of missing required placeholders."""
    missing = []
    for ph in _REQUIRED_PLACEHOLDERS:
        if ph not in tmpl:
            missing.append(ph)
    return missing


# --------------------------- api client ---------------------------

def _make_endpoint(base_url: str) -> str:
    base = base_url.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/chat/completions"


def _call_kimi(
    api_key: str,
    messages: list,
    model: str = DEFAULT_MODEL,
    temperature: float = 0.75,
    base_url: str = DEFAULT_BASE_URL,
    max_retries: int = 5,
    log=print,
) -> tuple[str, dict]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Connection": "close",  # Force server to close connection after each request
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }
    endpoint = _make_endpoint(base_url)
    last_err = None
    for attempt in range(1, max_retries + 1):
        try:
            # Fresh client per attempt, no keep-alive, force connection close
            with httpx.Client(timeout=120, http2=False) as client:
                resp = client.post(endpoint, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                usage = data.get("usage", {})
                return content, usage
        except Exception as e:
            last_err = e
            if attempt < max_retries:
                # Exponential backoff with jitter: 3s, 6s, 12s, 24s, 48s
                wait = 3 * (2 ** (attempt - 1))
                log(f"  [API Retry {attempt}/{max_retries}] {type(e).__name__}: {e}，{wait}s 后重试...")
                time.sleep(wait)
    raise last_err


def _format_usage(usage: dict) -> str:
    prompt = usage.get("prompt_tokens", 0)
    completion = usage.get("completion_tokens", 0)
    total = usage.get("total_tokens", 0)
    return f"{prompt}/{completion}/{total}"


def _clean_json(content: str) -> str:
    content = content.strip()
    # Remove markdown code blocks
    if content.startswith("```"):
        parts = content.split("```", 2)
        content = parts[-1].strip()
        if content.startswith("json"):
            content = content[4:].strip()
    # If content doesn't start with {, try to extract JSON object
    if not content.startswith("{"):
        import re
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            content = match.group(0)
    return content


def _safe_parse_json(content: str, log=print) -> dict:
    """Try multiple strategies to parse JSON, save raw on failure."""
    import re
    cleaned = _clean_json(content)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    # Try extracting just the outermost JSON object
    try:
        match = re.search(r"\{[\s\S]*?\}", cleaned)
        if match:
            return json.loads(match.group(0))
    except Exception:
        pass
    # Fix 3: model may use unescaped quotes inside rewritten string value.
    # Heuristic: replace double-quotes inside the "rewritten" value with single quotes.
    try:
        match = re.search(r'"rewritten"\s*:\s*"', cleaned)
        if match:
            start = match.end()
            # Walk forward to find the closing quote of the rewritten value
            # We need to handle escaped quotes \\"
            i = start
            while i < len(cleaned):
                if cleaned[i] == '\\' and i + 1 < len(cleaned) and cleaned[i + 1] == '"':
                    i += 2
                elif cleaned[i] == '"':
                    break
                else:
                    i += 1
            rewritten_raw = cleaned[start:i]
            # Replace unescaped internal double quotes with single quotes
            fixed_rewritten = rewritten_raw.replace('"', "'")
            fixed = cleaned[:start] + fixed_rewritten + cleaned[i:]
            return json.loads(fixed)
    except Exception:
        pass
    # Save raw for debugging
    debug_path = PROJECT_ROOT / "04_重构" / f"debug_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    debug_path.write_text(f"--- RAW ---\n{content}\n\n--- CLEANED ---\n{cleaned}", encoding="utf-8")
    log(f"  [Debug] JSON 解析失败，原始响应已保存: {debug_path.name}")
    raise ValueError(f"无法解析模型返回的 JSON，已保存调试文件: {debug_path.name}")


# --------------------------- unified call ---------------------------

def _default_analyze_tmpl() -> str:
    return """你是一位抖音百万赞文案拆解与重写专家。你的任务分两步：先深度拆解原文案的爆款基因，再基于拆解结果按指定策略重写一条新文案。两步必须在一次输出中完成。

【输入】
标题：{title}
文案：
{script}

重写策略：{strategy}
策略说明：{strategy_desc}

【风格锚定——极其重要】
在重写前，请先识别原文案的"语言指纹"：
1. 原文是用什么语气说话的？（轻松调侃 / 严肃分析 / 故事叙事 / 情绪煽动）
2. 原文的句子平均多长？（短促有力 / 长短交替 / 长句铺陈）
3. 原文的信息密度如何？（每句都有信息点 / 有留白和停顿 / 高密度轰炸）
4. 原文用什么类型的案例？（身边小事 / 商业大案 / 历史典故 / 虚构故事）

重写时必须锁定以上4个维度，新文案的语气、句长、密度、案例类型必须与原文高度一致。只换案例本身，不换说话方式。

【第一步：拆解思考】
在输出任何内容前，请先在心里完成以下分析（不需要输出思考过程）：
1. 这条视频为什么能火？是情绪共鸣、认知颠覆、还是痛点刺痛？
2. 开头 3 秒用了什么手段让人停不下来？
3. 整个叙述遵循了怎样的推进节奏？信息是如何层层递进的？
4. 如果我要模仿这条视频，最应该拿走的核心结构、金句和情绪节奏是什么？

【第二步：重写要求】
基于以上拆解，严格按照「{strategy}」策略重写。新文案必须：
1. 开头 3 秒必须有强钩子：用提问、反差、悬念或痛点刺痛，让观众无法划走。
2. 严格遵循原文案的逻辑骨架：信息推进的因果关系和节点顺序不能打乱。
3. 口语化、短句为主：适合对着镜头直接念，避免书面化长句和学术术语。
4. 字数控制：新文案字数控制在原文案的 80%~120% 之间。
5. 情绪节奏：必须覆盖原文案的情绪曲线节点，不能全程平铺直叙。
6. 至少化用或改写 1 条原金句：让观众感受到「同一个道理的另一种表达」。
7. 数据真实性原则：人物和故事可以虚构，但一旦涉及具体数据（价格、百分比、年份、人数、利润倍数等），必须贴近现实常识。原文案有明确数据的，保留或合理改写；原文案没有数据的，用模糊表述（"几十块""好几倍""不少钱"），严禁编造精确数字（如"199元手机壳""利润800%""9.9元矿泉水"）来凑论证。
8. 去 AI 味：像朋友聊天一样说话，允许口头禅、语气词、重复和冗余，不要像老师在讲课。禁止用排比句和学术总结词（"本质上是""归根结底""说白了"）。

【禁止事项】
- 禁止出现"首先...其次...最后..."这种汇报式结构
- 禁止在结尾加"你觉得呢？""欢迎在评论区留言"等互动套话
- 禁止用"让我们来看一看""大家有没有想过"等水时长废话
- 禁止编造虚假数据、虚假价格、虚假百分比来增强说服力
- 禁止输出任何文案以外的文字

【输出格式】
请严格输出以下格式的纯 JSON 对象。这是格式示例，不是内容模板——你需要根据实际输入填充真实内容：

{{
  "core_insight": "一句话核心观点（12~18字），穿透标题的底层认知",
  "hook": "开头3秒钩子分析（20~40字），说明用了什么技巧和为什么有效",
  "skeleton": "逻辑骨架（用→连接，4~6个节点），体现信息递进的因果关系",
  "emotion_curve": "情绪变化路径（用→连接，3~5个节点），从观众视角描述情绪流动",
  "golden_sentences": ["3~5句可复用金句，剥离具体案例后仍然通用"],
  "target_audience": "痛点人群画像（30字以内），包含人群+痛点+渴望",
  "rewritten": "重写后的完整文案正文，只包含文案，不要标题和解释"
}}

【致命约束——违反任何一条都会导致程序崩溃】
1. 你的全部输出必须且只能是上面格式的合法 JSON，没有任何前缀、后缀、解释或 markdown 代码块标记。
2. 不要写"以下是我的分析""这是JSON输出"等任何前言或后语。
3. 整个响应的第一个字符必须是 `{{`，最后一个字符必须是 `}}`。
4. JSON 内部所有字符串必须使用双引号 `"`，不能使用单引号 `'`。
5. rewritten 字段的值必须是纯文案正文字符串，禁止在里面嵌套 JSON 或添加任何元信息。
6. 确保每个字段都存在，值为空字符串 `""` 也可以，但不能缺省字段。

【现在直接开始输出，第一个字符必须是 `{{`】
"""


def analyze_and_rewrite(
    api_key: str,
    title: str,
    script: str,
    strategy: str,
    strategy_desc: str,
    model: str = DEFAULT_MODEL,
    base_url: str = DEFAULT_BASE_URL,
    log=print,
) -> tuple[dict, dict]:
    """Unified single-shot: dissect + rewrite in one API call."""
    tmpl = _load_prompt("analyze")
    if not tmpl:
        tmpl = _default_analyze_tmpl()

    prompt = (
        tmpl
        .replace("{title}", title)
        .replace("{script}", script)
        .replace("{strategy}", strategy)
        .replace("{strategy_desc}", strategy_desc)
    )

    content, usage = _call_kimi(
        api_key,
        [{"role": "user", "content": prompt}],
        model=model,
        temperature=0.75,
        base_url=base_url,
        log=log,
    )
    return _safe_parse_json(content), usage


# --------------------------- obsidian helpers ---------------------------

def _update_obsidian(
    author: str,
    likes_label: str,
    safe_title: str,
    title: str,
    analysis: dict,
    strategy: str,
    sub_option: str,
    log=print,
):
    if not OBSIDIAN_DIR.exists():
        return
    pattern = f"*{author}_{likes_label}_{safe_title}.md"
    matches = sorted(
        OBSIDIAN_DIR.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True
    )

    golden = analysis.get("golden_sentences", [])
    if isinstance(golden, str):
        golden = [golden]
    golden_md = "\n".join(f"  - {s}" for s in golden)

    strategy_label = strategy + (f" — {sub_option}" if sub_option else "")
    block = [
        "",
        "---",
        "",
        f"## AI 拆解与重写（{strategy_label}）",
        "",
        f"- **核心观点**: {analysis.get('core_insight', '')}",
        f"- **钩子**: {analysis.get('hook', '')}",
        f"- **逻辑骨架**: {analysis.get('skeleton', '')}",
        f"- **情绪曲线**: {analysis.get('emotion_curve', '')}",
        f"- **目标人群**: {analysis.get('target_audience', '')}",
        "- **金句**:",
        golden_md if golden_md else "  - 无",
        "",
        "### 重写文案",
        "",
        analysis.get("rewritten", "").strip(),
        "",
    ]
    content = "\n".join(block)

    if matches:
        target = matches[0]
        original = target.read_text(encoding="utf-8")
        if "\n## AI 拆解与重写" in original:
            original = original.split("\n## AI 拆解与重写", 1)[0]
        target.write_text(original.rstrip() + "\n" + content, encoding="utf-8")
        log(f"  [Obsidian] 已更新到 {target.name}")
    else:
        fallback_name = f"analysis_{author}_{likes_label}_{safe_title}.md"
        if len(fallback_name) > 200:
            fallback_name = fallback_name[:200] + ".md"
        fallback_path = OBSIDIAN_DIR / fallback_name
        fallback_path.write_text(
            f"# {safe_title}\n\n" + content, encoding="utf-8"
        )
        log(f"  [Obsidian] 未找到原文案，已新建 {fallback_name}")


def _build_analysis_md(
    title: str, row: dict, analysis: dict, strategy: str, sub_option: str
) -> str:
    author = row.get("author", "")
    likes = int(row.get("likes", 0) or 0)
    likes_label = _format_likes_wan(likes)
    golden = analysis.get("golden_sentences", [])
    if isinstance(golden, str):
        golden = [golden]
    golden_md = "\n".join(f"- {s}" for s in golden)

    lines = [
        "---",
        f"title: {title}",
        f"author: {author}",
        f"likes: {likes_label}",
        f"strategy: {strategy}" + (f"（{sub_option}）" if sub_option else ""),
        f"core_insight: {analysis.get('core_insight', '')}",
        f"hook: {analysis.get('hook', '')}",
        f"skeleton: {analysis.get('skeleton', '')}",
        f"emotion_curve: {analysis.get('emotion_curve', '')}",
        f"target_audience: {analysis.get('target_audience', '')}",
        "---",
        "",
        "# 金句",
        "",
        golden_md if golden_md else "- 无",
        "",
        "# 重写文案",
        "",
        analysis.get("rewritten", "").strip(),
    ]
    return "\n".join(lines)


# --------------------------- batch processor ---------------------------

async def batch_analyze(
    excel_path: Path,
    api_key: str,
    strategy: str,
    sub_option: str = "",
    model: str = DEFAULT_MODEL,
    base_url: str = DEFAULT_BASE_URL,
    log=print,
    progress_callback=None,
) -> Path | None:
    """Unified batch: dissect + rewrite in one API call per video."""
    if not excel_path.exists():
        log(f"[Error] Excel not found: {excel_path}")
        return None

    df = pd.read_excel(excel_path)
    if "whisper_text" not in df.columns:
        log("[Error] Excel 中没有 whisper_text 列，请先完成文案提取（Phase 2）")
        return None

    # Validate external prompt if present
    tmpl = _load_prompt("analyze")
    if tmpl:
        missing = _validate_prompt(tmpl)
        if missing:
            log(f"[Warn] prompts/analyze.txt 缺少必需占位符: {missing}，将使用内置默认 prompt")

    strategy_desc = {
        "换案例重写": "保留原文案的所有爆款要素（钩子结构、论证骨架、情绪节奏、金句位置），只把里面的案例/故事/数据换成全新的。新案例和原案例可以完全不同（甚至可以换行业/换场景），但必须承担同样的论证功能——原案例是用来证明什么道理的，新案例也要用来证明同一个道理。说话方式、信息密度、句子长短、段落节奏尽量贴近原文，像同一个博主在讲另一个版本的同一期视频。",
        "换角度重写": f"保留原文案的所有案例和故事，但用「{sub_option}」视角重新解读这些案例。不是换个说法说同样的话，而是用{sub_option}的底层逻辑重新解释同一个现象。语气、信息密度、句子长度保持原文不变。",
    }.get(strategy, "保留核心观点，对文案进行优化重写。")

    total = len(df)
    records = []
    total_tokens = {"prompt": 0, "completion": 0}

    for idx, row in df.iterrows():
        title = str(row.get("title", ""))
        script = str(row.get("whisper_text", ""))
        display = title[:24] if title else f"第{idx + 1}条"
        progress_num = idx + 1

        if not script.strip():
            log(f"[{progress_num}/{total}] {display}: 文案为空，跳过")
            if progress_callback:
                progress_callback(progress_num, total, f"跳过 {display}")
            records.append({
                "title": title,
                "core_insight": "",
                "hook": "",
                "skeleton": "",
                "emotion_curve": "",
                "golden_sentences": "",
                "target_audience": "",
                "rewritten": "",
            })
            continue

        try:
            log(f"[{progress_num}/{total}] 拆解+重写: {display}")
            if progress_callback:
                progress_callback(progress_num, total, f"等待 API 响应: {display}")
            analysis, usage = await asyncio.to_thread(
                analyze_and_rewrite,
                api_key,
                title,
                script,
                strategy,
                strategy_desc,
                model,
                base_url,
                log,
            )
            total_tokens["prompt"] += usage.get("prompt_tokens", 0)
            total_tokens["completion"] += usage.get("completion_tokens", 0)
            log(f"[{progress_num}/{total}] 完成: {display} | tokens {_format_usage(usage)}")

            # Save single analysis md
            author = _sanitize_filename(str(row.get("author", "")))
            safe_title = _sanitize_filename(title)
            likes_label = _format_likes_wan(int(row.get("likes", 0) or 0))
            md_name = f"{author}_{likes_label}_{safe_title}.md"
            if len(md_name) > 150:
                md_name = md_name[:150] + ".md"
            md_path = REWRITE_MD_DIR / md_name
            md_content = _build_analysis_md(
                title, row.to_dict(), analysis, strategy, sub_option
            )
            md_path.write_text(md_content, encoding="utf-8")

            # Save standalone rewritten text (pure copywriting, no metadata)
            txt_name = md_name.replace(".md", ".txt")
            txt_path = REWRITE_TXT_DIR / txt_name
            txt_content = analysis.get("rewritten", "").strip()
            if txt_content:
                txt_path.write_text(txt_content, encoding="utf-8")

            _update_obsidian(
                author, likes_label, safe_title, title, analysis, strategy, sub_option, log=log
            )

            records.append({
                "title": title,
                "core_insight": analysis.get("core_insight", ""),
                "hook": analysis.get("hook", ""),
                "skeleton": analysis.get("skeleton", ""),
                "emotion_curve": analysis.get("emotion_curve", ""),
                "golden_sentences": " / ".join(analysis.get("golden_sentences", [])),
                "target_audience": analysis.get("target_audience", ""),
                "rewritten": analysis.get("rewritten", ""),
            })
        except Exception as e:
            log(f"[Error] {display}: {e}")
            records.append({
                "title": title,
                "core_insight": "",
                "hook": "",
                "skeleton": "",
                "emotion_curve": "",
                "golden_sentences": "",
                "target_audience": "",
                "rewritten": "",
            })

        # Rate limit cooldown between requests (not after the last one)
        # Wait longer to avoid server-side connection throttling
        if progress_num < total:
            log(f"  [{progress_num}/{total}] 冷却 5 秒，避免触发服务端限流...")
            if progress_callback:
                progress_callback(progress_num, total, f"冷却中 ({progress_num}/{total})")
            await asyncio.sleep(5)

    if progress_callback:
        progress_callback(total, total, "保存结果 ...")

    result_df = pd.DataFrame(records)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = REWRITE_DIR / f"rewritten_{timestamp}.xlsx"
    result_df.to_excel(out_path, index=False)

    log(f"[Summary] 共 {total} 条，已输出: {out_path.name}")
    log(f"[Tokens] prompt={total_tokens['prompt']}, completion={total_tokens['completion']}")
    log(f"[MD Saved] {REWRITE_MD_DIR}")
    return out_path
