"""Record a dashboard demo video (benchmark + chat) with Playwright.

Prereqs:
  pip install playwright
  playwright install chromium
  uvicorn src.api.main:app --host 127.0.0.1 --port 8000   (in another shell)

Usage:
  python scripts/record_demo_video.py [--url http://127.0.0.1:8000]
                                     [--out videos]
                                     [--model gpt-oss:20b]
                                     [--smoke]

The browser session is recorded to a .webm file by Playwright; if ffmpeg is
on PATH it is converted to .mp4 at the end.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright, Page
except ImportError:  # pragma: no cover
    print("Playwright is not installed. Run: pip install playwright && playwright install chromium")
    sys.exit(1)


def wait_idle(page: Page, ms: int = 800) -> None:
    """Small human-like pause so the video is readable."""
    page.wait_for_timeout(ms)


def ask_chat(page: Page, question: str, timeout_ms: int = 300_000) -> None:
    """Type a question in the chat and wait for the agent bubble to finish."""
    before = page.locator(".chat-row.agent:not(#typing-row)").count()
    page.fill("#chat-input", question)
    wait_idle(page, 400)
    page.press("#chat-input", "Enter")
    page.wait_for_function(
        """(before) => {
            const rows = document.querySelectorAll('.chat-row.agent:not(#typing-row)');
            return rows.length > before && !document.getElementById('typing-row');
        }""",
        arg=before,
        timeout=timeout_ms,
    )
    wait_idle(page, 1500)


def drive(page: Page, url: str, model: str | None, smoke: bool, chat_only: bool = False) -> None:
    """Walk through the dashboard: benchmark run (live logs) then chat Q&A."""
    print(f"[video] opening {url}")
    page.goto(url, wait_until="domcontentloaded")
    wait_idle(page, 2500)

    if not chat_only:
        _benchmark_segment(page, model, smoke)
    _chat_segment(page)
    wait_idle(page, 1500)


def _chat_segment(page: Page) -> None:
    # --- Chat questions ---------------------------------------------------
    page.click('button.nav-item[data-view="chat"]')
    page.wait_for_selector("#chat-input", timeout=20_000)
    wait_idle(page, 1500)
    for q in [
        "Show inventory summary",
        "Which products are low in stock?",
        "Make a bar chart of the top sellers",
    ]:
        print(f"[video] chat: {q}")
        try:
            ask_chat(page, q)
        except Exception as exc:  # keep recording even if one answer times out
            print(f"[video] chat question failed/timed out: {exc}")
        page.locator("#chat-thread").last.scroll_into_view_if_needed()
        wait_idle(page, 2500)


def _benchmark_segment(page: Page, model: str | None, smoke: bool) -> None:
    # --- 1. Benchmarking page -------------------------------------------------
    page.click('button.nav-item[data-view="benchmark"]')
    page.wait_for_selector("#bench-start", timeout=30_000)
    wait_idle(page, 2500)  # show model list + prompt list

    # keep only the chosen model checked
    checked = page.locator(".bench-model:checked")
    values = [checked.nth(i).get_attribute("value") for i in range(checked.count())]
    target = model if model in values else (values[0] if values else None)
    for i in range(page.locator(".bench-model").count()):
        box = page.locator(".bench-model").nth(i)
        if box.get_attribute("value") == target:
            if not box.is_checked():
                box.check()
        elif box.is_checked():
            box.uncheck()
    wait_idle(page, 1200)

    if smoke:
        page.click("#bench-smoke")  # first 5 prompts only
    wait_idle(page, 800)
    page.select_option("#bench-mode", "baseline")
    page.fill("#bench-repeats", "1")
    wait_idle(page, 1000)

    # --- 2. Start run, watch logs --------------------------------------------
    page.click("#bench-start")
    print("[video] benchmark started; watching live logs")
    deadline = time.time() + 30 * 60
    shown_trace = shown_rows = 0
    while time.time() < deadline:
        status = page.inner_text("#bench-status")
        if "Done" in status or "Failed" in status:
            break
        if shown_trace < 2:
            page.locator("#bench-trace").scroll_into_view_if_needed()
            wait_idle(page, 6000)
            shown_trace += 1
        elif shown_rows < 3:
            page.locator("#bench-table-wrap").scroll_into_view_if_needed()
            wait_idle(page, 6000)
            shown_rows += 1
        else:
            wait_idle(page, 4000)
    status = page.inner_text("#bench-status")
    print(f"[video] benchmark finished with status: {status}")
    wait_idle(page, 2000)
    page.locator("#bench-status").scroll_into_view_if_needed()
    wait_idle(page, 1500)
    for sel in ("#bench-summary", "#bench-charts"):
        loc = page.locator(sel)
        if loc.count() and loc.is_visible():
            loc.scroll_into_view_if_needed()
            wait_idle(page, 4500)


def record(url: str, out_dir: Path, model: str | None, smoke: bool, chat_only: bool = False) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1366, "height": 900},
            record_video_dir=str(out_dir / "raw"),
            record_video_size={"width": 1366, "height": 900},
        )
        page = context.new_page()
        try:
            drive(page, url, model, smoke, chat_only)
        finally:
            video = page.video.path()
            context.close()  # finalizes the video file
            browser.close()
        print(f"[video] raw recording: {video}")
        return Path(video)


def to_mp4(webm: Path, out_dir: Path) -> Path | None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        print("[video] ffmpeg not found - keeping .webm")
        return None
    mp4 = out_dir / (webm.stem + ".mp4")
    subprocess.run(
        [ffmpeg, "-y", "-i", str(webm), "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", "-an", str(mp4)],
        check=False, capture_output=True,
    )
    if mp4.exists():
        print(f"[video] mp4: {mp4}")
        return mp4
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--out", default="videos")
    ap.add_argument("--model", default=None, help="model tag to keep selected (default: first in .env list)")
    ap.add_argument("--smoke", action="store_true", help="only first 5 prompts")
    ap.add_argument("--chat-only", action="store_true", help="record only the chat Q&A segment")
    args = ap.parse_args()

    out_dir = Path(args.out).resolve()
    webm = record(args.url, out_dir, args.model, args.smoke, args.chat_only)
    to_mp4(webm, out_dir)


if __name__ == "__main__":
    main()
