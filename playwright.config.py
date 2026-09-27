"""
Playwright configuration for PharmaIntel E2E testing.
Configures browsers, viewports, and test settings for:
- Backend API: http://localhost:18765
- Frontend: http://localhost:5173

浏览器配置：
- 默认使用 Microsoft Edge（channel="msedge"）
- Edge 已预装在 Windows 系统中，无需额外下载 Chromium
- 解决沙箱环境无法安装 Chromium 的问题
"""
import os
from dataclasses import dataclass
from typing import List, Optional
from playwright.sync_api import Playwright, Browser, BrowserContext, Page
from playwright.async_api import async_playwright


@dataclass
class ViewportConfig:
    name: str
    width: int
    height: int
    device_scale_factor: float = 1.0
    is_mobile: bool = False
    has_touch: bool = False


VIEWPORTS: List[ViewportConfig] = [
    ViewportConfig(
        name="desktop",
        width=1920,
        height=1080,
        device_scale_factor=1.0,
        is_mobile=False,
        has_touch=False
    ),
    ViewportConfig(
        name="tablet",
        width=768,
        height=1024,
        device_scale_factor=2.0,
        is_mobile=False,
        has_touch=True
    ),
    ViewportConfig(
        name="mobile",
        width=375,
        height=667,
        device_scale_factor=2.0,
        is_mobile=True,
        has_touch=True
    ),
]


BROWSERS = ["chromium"]  # 使用 chromium 引擎 + Edge channel

# 默认浏览器配置：Microsoft Edge（无需安装，系统自带）
DEFAULT_BROWSER_TYPE = "chromium"
DEFAULT_BROWSER_CHANNEL = "msedge"  # 关键：使用 Edge 而非 Chromium


BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:18765")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")


DEFAULT_TIMEOUT = 30000
NAVIGATION_TIMEOUT = 60000
ACTION_TIMEOUT = 15000


HEADLESS = os.getenv("PLAYWRIGHT_HEADLESS", "true").lower() == "true"
SLOW_MO = int(os.getenv("PLAYWRIGHT_SLOW_MO", "0"))


SCREENSHOT_ON_FAILURE = os.getenv("PLAYWRIGHT_SCREENSHOT", "true").lower() == "true"
VIDEO_ON_FAILURE = os.getenv("PLAYWRIGHT_VIDEO", "true").lower() == "true"
TRACE_ON_FAILURE = os.getenv("PLAYWRIGHT_TRACE", "true").lower() == "true"


class PlaywrightConfig:
    """Playwright test configuration manager."""
    
    def __init__(
        self,
        browser_type: str = DEFAULT_BROWSER_TYPE,
        browser_channel: str = DEFAULT_BROWSER_CHANNEL,
        viewport: Optional[ViewportConfig] = None,
        headless: bool = HEADLESS,
        slow_mo: int = SLOW_MO,
        base_url: str = FRONTEND_URL,
        api_url: str = BACKEND_URL,
    ):
        self.browser_type = browser_type
        self.browser_channel = browser_channel  # Edge channel
        self.viewport = viewport or VIEWPORTS[0]
        self.headless = headless
        self.slow_mo = slow_mo
        self.base_url = base_url
        self.api_url = api_url
    
    def get_launch_options(self) -> dict:
        """Get browser launch options."""
        return {
            "headless": self.headless,
            "slow_mo": self.slow_mo,
            "channel": self.browser_channel,  # 使用 Edge 浏览器
        }
    
    def get_context_options(self) -> dict:
        """Get browser context options."""
        return {
            "viewport": {
                "width": self.viewport.width,
                "height": self.viewport.height,
            },
            "device_scale_factor": self.viewport.device_scale_factor,
            "is_mobile": self.viewport.is_mobile,
            "has_touch": self.viewport.has_touch,
            "base_url": self.base_url,
            "ignore_https_errors": True,
            "java_script_enabled": True,
        }
    
    def get_trace_options(self) -> dict:
        """Get trace options for debugging."""
        return {
            "screenshots": True,
            "snapshots": True,
            "sources": True,
        }


def get_viewport_by_name(name: str) -> ViewportConfig:
    """Get viewport configuration by name."""
    for viewport in VIEWPORTS:
        if viewport.name == name:
            return viewport
    raise ValueError(f"Unknown viewport: {name}. Available: {[v.name for v in VIEWPORTS]}")


def get_all_viewport_names() -> List[str]:
    """Get all available viewport names."""
    return [v.name for v in VIEWPORTS]


def get_all_browser_types() -> List[str]:
    """Get all available browser types."""
    return BROWSERS.copy()


def is_backend_available() -> bool:
    """Check if backend API is available."""
    import httpx
    try:
        response = httpx.get(f"{BACKEND_URL}/health", timeout=5.0)
        return response.status_code == 200
    except Exception:
        return False


def is_frontend_available() -> bool:
    """Check if frontend is available."""
    import httpx
    try:
        response = httpx.get(FRONTEND_URL, timeout=5.0)
        return response.status_code == 200
    except Exception:
        return False


PYTEST_PLAYWRIGHT_OPTIONS = {
    "browser_channel": DEFAULT_BROWSER_CHANNEL,  # 使用 Edge (msedge)
    "headless": HEADLESS,
    "browser_type": DEFAULT_BROWSER_TYPE,
    "launch_options": {
        "headless": HEADLESS,
        "slow_mo": SLOW_MO,
        "channel": DEFAULT_BROWSER_CHANNEL,  # 关键：Edge 浏览器
    },
    "context_options": {
        "viewport": {"width": 1920, "height": 1080},
        "base_url": FRONTEND_URL,
        "ignore_https_errors": True,
    },
    "screenshot": "only-on-failure" if SCREENSHOT_ON_FAILURE else "off",
    "video": "retain-on-failure" if VIDEO_ON_FAILURE else "off",
    "trace": "retain-on-failure" if TRACE_ON_FAILURE else "off",
}


if __name__ == "__main__":
    print("Playwright Configuration for PharmaIntel")
    print("=" * 50)
    print(f"Backend URL: {BACKEND_URL}")
    print(f"Frontend URL: {FRONTEND_URL}")
    print(f"Headless: {HEADLESS}")
    print(f"Available browsers: {BROWSERS}")
    print(f"Available viewports: {[v.name for v in VIEWPORTS]}")
    print(f"Backend available: {is_backend_available()}")
    print(f"Frontend available: {is_frontend_available()}")
