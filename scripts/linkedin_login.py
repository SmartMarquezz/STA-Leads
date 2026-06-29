#!/usr/bin/env python3
"""One-time LinkedIn login — saves browser session for the agent."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.linkedin_agent.config import get_linkedin_settings


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Install Playwright first: pip install playwright && playwright install chromium")
        return 1

    settings = get_linkedin_settings()
    settings.browser_state_path.parent.mkdir(parents=True, exist_ok=True)

    print("Opening LinkedIn in a visible browser window.")
    print("Log in as Jim, then press Enter here to save the session.")
    print(f"Session will be saved to: {settings.browser_state_path}")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded")
        input("Press Enter after you are logged in and can see the feed...")
        context.storage_state(path=str(settings.browser_state_path))
        context.close()
        browser.close()

    print("LinkedIn session saved.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
