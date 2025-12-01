"""
Listen to network traffic on a basket page and surface promo/coupon data.

The script opens a page with Playwright, inspects every response body,
and prints anything that looks like a promotion (keywords or coupon codes).
"""

import argparse
import asyncio
import json
from pathlib import Path
import re
from typing import Any, Dict, Iterable, List, Set, Tuple

from playwright.async_api import Response, TimeoutError as PlaywrightTimeoutError, async_playwright

DEFAULT_KEYWORDS = [
    "coupon",
    "coupon_code",
    "promo",
    "promotion",
    "promotions",
    "discount",
    "voucher",
    "offer",
    "basketoffer",
]

# Loose pattern for codes like SAVE10, ABCD-1234, etc.
COUPON_PATTERN = re.compile(r"\b[A-Z0-9][A-Z0-9\-]{3,12}\b")
MAX_BODY_BYTES = 750_000  # avoid dumping huge binaries


def iter_strings(value: Any) -> Iterable[Tuple[str, str]]:
    """Yield (path, string) pairs from arbitrary JSON-like data."""
    stack: List[Tuple[str, Any]] = [("", value)]
    while stack:
        path, current = stack.pop()
        if isinstance(current, dict):
            for key, val in current.items():
                stack.append((f"{path}.{key}" if path else str(key), val))
        elif isinstance(current, list):
            for idx, item in enumerate(current):
                stack.append((f"{path}[{idx}]", item))
        else:
            text = current if isinstance(current, str) else str(current)
            yield path or "root", text


def find_hits_in_json(data: Any, keywords: List[str]) -> List[str]:
    hits: List[str] = []
    kw_set = {kw.lower() for kw in keywords}
    for path, text in iter_strings(data):
        lower = text.lower()
        if any(kw in lower for kw in kw_set):
            hits.append(f"{path}: {text}")
        code_match = COUPON_PATTERN.search(text)
        if code_match:
            hits.append(f"{path}: {code_match.group(0)}")
    return hits


def find_hits_in_text(text: str, keywords: List[str]) -> List[str]:
    hits: List[str] = []
    lower = text.lower()
    for kw in keywords:
        if kw.lower() in lower:
            hits.append(f"keyword:{kw}")
    code_match = COUPON_PATTERN.search(text)
    if code_match:
        hits.append(f"code:{code_match.group(0)}")
    return hits


async def sniff(
    url: str, stay_ms: int, headless: bool, keywords: List[str], json_only: bool
) -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless)
        page = await browser.new_page()
        pending: Set[asyncio.Task] = set()

        def on_response(response: Response) -> None:
            task = asyncio.create_task(process_response(response, keywords, json_only))
            pending.add(task)
            task.add_done_callback(lambda t: pending.discard(t))

        page.on("response", on_response)
        print(f"Navigating to {url} ...")
        try:
            await page.goto(url, wait_until="networkidle", timeout=60_000)
        except PlaywrightTimeoutError:
            print("Navigation timed out after 60s; continuing to listen anyway.")
        print(f"Listening for {stay_ms/1000:.1f}s. Interact with the page if needed.")
        await page.wait_for_timeout(stay_ms)
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        await browser.close()


async def process_response(
    response: Response, keywords: List[str], json_only: bool
) -> None:
    ctype = (response.headers.get("content-type") or "").lower()
    if "text" not in ctype and "json" not in ctype and "javascript" not in ctype:
        return
    if json_only and "json" not in ctype:
        return
    try:
        body = await response.body()
    except Exception:
        return
    if not body:
        return

    body = body[:MAX_BODY_BYTES]
    text = body.decode("utf-8", errors="ignore")
    hits: List[str] = []

    # Try JSON first for structured hits.
    if "json" in ctype:
        try:
            parsed = json.loads(text)
            hits.extend(find_hits_in_json(parsed, keywords))
        except Exception:
            pass

    # Fallback to plain text matching.
    hits.extend(find_hits_in_text(text, keywords))

    if hits:
        print("\n--- Possible promo/coupon found ---")
        print(f"URL: {response.url}")
        print(f"Status: {response.status} | Content-Type: {ctype}")
        for item in hits:
            print(f"  - {item}")
        print("-----------------------------------")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Open a basket page and surface promo/coupon data from network responses."
    )
    parser.add_argument(
        "url",
        nargs="?",
        help="Basket page URL to inspect (can be omitted if provided in config)",
    )
    parser.add_argument(
        "--stay",
        type=float,
        default=None,
        help="Seconds to keep listening after the page is loaded",
    )
    parser.add_argument(
        "--headful",
        action="store_true",
        help="Show the browser instead of running headless",
    )
    parser.add_argument(
        "--keyword",
        action="append",
        default=[],
        help="Extra keyword to look for (can be repeated)",
    )
    parser.add_argument(
        "--json-only",
        action="store_true",
        help="Skip non-JSON responses to reduce noise",
    )
    parser.add_argument(
        "--config",
        help="Path to JSON config file (default: coupons-find/config.json)",
    )
    return parser.parse_args()


def load_config(config_arg: str | None) -> Dict[str, Any]:
    if config_arg:
        path = Path(config_arg)
    else:
        path = Path(__file__).with_name("config.json")
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        raise SystemExit(f"Failed to read config at {path}: {exc}")


def main() -> None:
    args = parse_args()
    config = load_config(args.config)

    url = args.url or config.get("url")
    if not url:
        raise SystemExit("No URL provided. Pass one on the command line or in config.json.")

    stay_seconds = args.stay if args.stay is not None else config.get("stay", 12.0)
    headful = args.headful or config.get("headful", False)
    json_only = args.json_only or config.get("json_only", False)
    keywords = DEFAULT_KEYWORDS + config.get("keywords", []) + args.keyword
    stay_ms = int(float(stay_seconds) * 1000)
    asyncio.run(
        sniff(url, stay_ms, not headful, keywords, json_only=json_only)
    )


if __name__ == "__main__":
    main()
