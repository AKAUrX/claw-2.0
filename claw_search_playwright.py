# -*- coding: utf-8 -*-
"""
Playwright-based Douyin keyword search fallback.
Uses a real Chromium browser to trigger the search API and intercepts the JSON responses.
"""

import asyncio
import random
from pathlib import Path

from playwright.async_api import async_playwright

TKD_DIR = Path(__file__).parent / "TikTokDownloader"


def _parse_cookie_pairs(cookie_str: str):
    pairs = []
    for pair in cookie_str.split(";"):
        pair = pair.strip()
        if not pair or "=" not in pair:
            continue
        key, value = pair.split("=", 1)
        pairs.append((key.strip(), value.strip()))
    return pairs


async def fetch_search_playwright(
    cookie_str: str,
    keyword: str,
    pages: int = 8,
    sort_type: int = 1,
    log=print,
) -> list[dict]:
    """
    Search Douyin by keyword using Playwright.
    Returns a list of raw video dicts (compatible with claw_fetch.extract_video_info).
    """
    all_items = []

    async with async_playwright() as p:
        browser_type = p.chromium
        launch_kwargs = {
            "headless": False,
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--disable-web-security",
                "--disable-features=IsolateOrigins,site-per-process",
                "--window-size=1920,1080",
                "--start-maximized",
            ],
        }
        launch_errs = []
        try:
            browser = await browser_type.launch(**launch_kwargs, channel="chrome")
            log("[Playwright] 使用系统 Chrome 启动")
        except Exception as e:
            launch_errs.append(f"Chrome: {e}")
            try:
                browser = await browser_type.launch(**launch_kwargs, channel="msedge")
                log("[Playwright] 使用系统 Edge 启动")
            except Exception as e2:
                launch_errs.append(f"Edge: {e2}")
                try:
                    browser = await browser_type.launch(**launch_kwargs)
                    log("[Playwright] 使用内置 Chromium 启动")
                except Exception as e3:
                    launch_errs.append(f"Chromium: {e3}")
                    log(f"[Playwright] 浏览器启动失败: {'; '.join(launch_errs)}")
                    raise RuntimeError(f"Playwright 浏览器启动失败: {'; '.join(launch_errs)}") from e3

        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36",
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )
        page = await context.new_page()

        # 1. Seed cookies via a dummy visit
        await page.goto("https://www.douyin.com", wait_until="domcontentloaded")
        await asyncio.sleep(random.uniform(0.5, 1.0))
        for key, value in _parse_cookie_pairs(cookie_str):
            try:
                await context.add_cookies([{
                    "name": key,
                    "value": value,
                    "domain": ".douyin.com",
                    "path": "/",
                }])
            except Exception:
                pass

        # 1b. Refresh Douyin so its JS generates a browser-native msToken tied to our session.
        await page.goto("https://www.douyin.com", wait_until="domcontentloaded")
        await asyncio.sleep(random.uniform(4, 6))
        cookies_now = await context.cookies()
        ms_token = next((c["value"] for c in cookies_now if c["name"] == "msToken"), None)
        if ms_token:
            try:
                await context.add_cookies([{
                    "name": "msToken",
                    "value": ms_token,
                    "domain": ".douyin.com",
                    "path": "/",
                }])
                log("[Playwright] 浏览器自生成 msToken 已注入")
            except Exception:
                pass

        intercepted_responses = []

        async def handle_route(route, request):
            url = request.url
            if "aweme/v1/web/search/item/" in url or "aweme/v1/web/general/search/single/" in url:
                try:
                    response = await route.fetch()
                    body = await response.json()
                    intercepted_responses.append(body)
                    log(f"[Playwright Search] 拦截到 API 响应 ({len(intercepted_responses)})")
                except Exception as e:
                    log(f"[Playwright Search] Intercept parse error: {e}")
                await route.fulfill(response=response)
            else:
                await route.fallback()

        await page.route("**/*", handle_route)

        # 2. Navigate to search page
        # sort_type: 0=综合, 1=最多点赞, 2=最新发布
        sort_label = {0: "综合排序", 1: "最多点赞", 2: "最新发布"}.get(sort_type, "综合排序")
        search_url = f"https://www.douyin.com/search/{keyword}?type=video&sort_type={sort_type}"
        log(f"[Playwright Search] 正在搜索 '{keyword}' ({sort_label}) ...")
        await page.goto(search_url, wait_until="domcontentloaded")
        await asyncio.sleep(random.uniform(5, 7))
        try:
            title = await page.title()
            log(f"[Playwright Search] 当前页面标题: {title}")
            debug_png = Path(__file__).parent / "debug_search.png"
            await page.screenshot(path=str(debug_png), full_page=True)
            log(f"[Playwright Search] 已保存页面截图: {debug_png.name}")
        except Exception:
            pass

        # 3. Scroll to trigger more pages
        for i in range(pages - 1):
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await asyncio.sleep(random.uniform(4, 6))

        await browser.close()

    # 4. Parse intercepted responses & deduplicate by aweme_id
    log(f"[Playwright Search] '{keyword}' 捕获到 {len(intercepted_responses)} 次 API 响应")
    seen_ids = set()
    for resp in intercepted_responses:
        data = resp.get("data") or resp.get("aweme_list") or []
        if not isinstance(data, list):
            continue
        for item in data:
            if isinstance(item, dict):
                aweme_id = item.get("aweme_id") if "aweme_id" in item else (item.get("aweme_info") or {}).get("aweme_id")
                if aweme_id and aweme_id in seen_ids:
                    continue
                if aweme_id:
                    seen_ids.add(aweme_id)
                all_items.append(item)

    log(f"[Playwright Search] '{keyword}' 去重后有效视频数: {len(all_items)}")
    return all_items


async def test():
    cookie_file = TKD_DIR / "cookie.txt"
    cookie_str = cookie_file.read_text(encoding="utf-8").strip() if cookie_file.exists() else ""
    items = await fetch_search_playwright(cookie_str, "认知", pages=2, log=print)
    print(f"最终获取: {len(items)} 条")
    if items:
        print("第一条 keys:", list(items[0].keys())[:10])


if __name__ == "__main__":
    asyncio.run(test())
