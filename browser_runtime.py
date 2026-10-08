"""Explicit browser selection for isolated Windows distribution.

Normal application defaults stay with the existing Edge choice. Portable mode
uses its supplied Chromium and retains browser security checks and sandboxing.
"""
import os


def browser_launch_options(**options):
    result = dict(options)
    if os.environ.get("MATRIX_PORTABLE_MODE") != "1":
        return result
    channel = os.environ.get("MATRIX_BROWSER_CHANNEL", "chromium")
    if channel not in {"chromium", "msedge", "chrome"}:
        raise ValueError("Unsupported explicit portable browser channel")
    if channel == "chromium":
        result.pop("channel", None)
    else:
        result["channel"] = channel
    unsafe = {"--no-sandbox", "--disable-setuid-sandbox", "--disable-web-security",
              "--ignore-certificate-errors", "--disable-site-isolation-trials"}
    result["args"] = [arg for arg in result.get("args", [])
                      if arg.split("=", 1)[0] not in unsafe
                      and not (arg.startswith("--disable-features=") and
                               any(x in arg for x in ("IsolateOrigins", "site-per-process")))]
    result["chromium_sandbox"] = True
    return result
