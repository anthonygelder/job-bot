from __future__ import annotations

import random
from contextlib import contextmanager
from pathlib import Path

import structlog
from playwright.sync_api import sync_playwright, BrowserContext, Page

log = structlog.get_logger()

_STEALTH_SCRIPT = """
() => {
    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
    Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
    Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
    window.chrome = { runtime: {} };
    const origQuery = window.navigator.permissions.query;
    window.navigator.permissions.query = (parameters) =>
        parameters.name === 'notifications'
            ? Promise.resolve({ state: Notification.permission })
            : origQuery(parameters);
}
"""

_USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]


@contextmanager
def browser_context(
    headless: bool = True,
    user_data_dir: str = "data/browser_profile",
    slow_mo_ms: int = 150,
    viewport_width: int = 1440,
    viewport_height: int = 900,
):
    user_data_path = Path(user_data_dir)
    user_data_path.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        context: BrowserContext = pw.chromium.launch_persistent_context(
            user_data_dir=str(user_data_path),
            headless=headless,
            slow_mo=slow_mo_ms,
            user_agent=random.choice(_USER_AGENTS),
            viewport={"width": viewport_width, "height": viewport_height},
            locale="en-US",
            timezone_id="America/Los_Angeles",
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-features=IsolateOrigins,site-per-process",
            ],
            ignore_default_args=["--enable-automation"],
        )
        context.add_init_script(_STEALTH_SCRIPT)
        log.info("browser_context_opened", headless=headless)
        try:
            yield context
        finally:
            context.close()
            log.info("browser_context_closed")


def is_captcha_page(page: Page) -> bool:
    selectors = [
        "iframe[src*='recaptcha']",
        "iframe[src*='hcaptcha']",
        ".g-recaptcha",
        "#captcha",
        "[data-sitekey]",
    ]
    return any(page.query_selector(sel) for sel in selectors)


def human_type(page: Page, selector: str, text: str) -> None:
    locator = page.locator(selector)
    locator.click()
    for char in text:
        locator.type(char, delay=random.randint(40, 120))


def human_click(page: Page, selector: str) -> None:
    locator = page.locator(selector)
    locator.scroll_into_view_if_needed()
    locator.click(delay=random.randint(50, 150))
