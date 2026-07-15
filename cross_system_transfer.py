#!/usr/bin/env python3
"""
Cross-System Copy-Paste Transfer Script

Automates the workflow of copying cell text from System A (row by row)
and pasting it into System B (row by row), where the two systems have
different cookies / login sessions.

Workflow per row:
  1. System A: locate current row -> extract cell text (copy)
  2. Switch to System B
  3. System B: locate corresponding row -> fill input field (paste)
  4. Switch back to System A -> advance to next row
  5. Repeat until total_rows is reached

Technology: Python + Playwright (multi BrowserContext for cookie isolation)

Usage:
  python cross_system_transfer.py --config config.json
  python cross_system_transfer.py --config config.json --start-row 5
  python cross_system_transfer.py --config config.json --dry-run

Prerequisites:
  pip install playwright
  python -m playwright install chromium
"""

import argparse
import json
import logging
import sys
import time
from pathlib import Path
from datetime import datetime

try:
    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
except ImportError:
    print("[FATAL] Playwright is not installed.")
    print("  pip install playwright")
    print("  python -m playwright install chromium")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

def setup_logging(log_file: str | None = None, verbose: bool = False):
    """Configure logging to console and optional file."""
    level = logging.DEBUG if verbose else logging.INFO
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))

    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
        handlers=handlers,
    )
    return logging.getLogger("transfer")


# ---------------------------------------------------------------------------
# Cookie helpers
# ---------------------------------------------------------------------------

def parse_cookie_string(cookie_str: str, domain: str) -> list[dict]:
    """
    Parse a raw cookie header string into Playwright cookie objects.

    Example input:
      "name1=value1; name2=value2"

    Returns a list of cookie dicts suitable for context.add_cookies().
    """
    cookies = []
    for pair in cookie_str.split(";"):
        pair = pair.strip()
        if not pair or "=" not in pair:
            continue
        name, value = pair.split("=", 1)
        cookies.append({
            "name": name.strip(),
            "value": value.strip(),
            "domain": domain,
            "path": "/",
        })
    return cookies


def load_cookies(cookie_config, domain: str) -> list[dict]:
    """
    Load cookies from config which can be:
    - A list of cookie dicts (used directly)
    - A string (parsed as cookie header)
    - A file path (reads and parses the file content)
    """
    if isinstance(cookie_config, list):
        return cookie_config

    if isinstance(cookie_config, str):
        # Check if it's a file path
        cookie_path = Path(cookie_config)
        if cookie_path.exists():
            content = cookie_path.read_text(encoding="utf-8").strip()
            # Try parsing as JSON first
            try:
                return json.loads(content)
            except json.JSONDecodeError:
                pass
            # Fall back to cookie string parsing
            return parse_cookie_string(content, domain)
        # Treat as raw cookie string
        return parse_cookie_string(cookie_config, domain)

    return []


def get_domain_from_url(url: str) -> str:
    """Extract domain from URL for cookie assignment."""
    from urllib.parse import urlparse
    parsed = urlparse(url)
    return parsed.hostname or ""


# ---------------------------------------------------------------------------
# Core transfer logic
# ---------------------------------------------------------------------------

class CrossSystemTransfer:
    """Manages the A->B copy-paste workflow using two Playwright contexts."""

    def __init__(self, config: dict, logger: logging.Logger):
        self.config = config
        self.logger = logger
        self.sys_a = config["system_a"]
        self.sys_b = config["system_b"]
        self.total_rows = config["total_rows"]
        self.delay = config.get("delay_between_rows_ms", 500)
        self.retry_count = config.get("retry_count", 2)
        self.headless = config.get("headless", False)
        self.slow_mo = config.get("slow_mo_ms", 100)
        self.screenshot_on_error = config.get("screenshot_on_error", True)
        self.output_dir = Path(config.get("output_dir", "./output"))
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def run(self, start_row: int = 0, dry_run: bool = False) -> dict:
        """
        Execute the transfer workflow.

        Args:
            start_row: Row index to start from (0-based), for resuming.
            dry_run: If True, only read from A without writing to B.

        Returns:
            Summary dict with success/failure counts.
        """
        summary = {
            "total": self.total_rows,
            "completed": 0,
            "failed": 0,
            "skipped": start_row,
            "errors": [],
        }

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=self.headless,
                slow_mo=self.slow_mo,
            )

            # --- Create two isolated browser contexts (different cookies) ---
            ctx_a = self._create_context(browser, self.sys_a)
            ctx_b = self._create_context(browser, self.sys_b)

            page_a = ctx_a.new_page()
            page_b = ctx_b.new_page()

            try:
                # --- Navigate both systems to their starting pages ---
                self.logger.info("Navigating to System A: %s", self.sys_a["url"])
                page_a.goto(self.sys_a["url"], wait_until="domcontentloaded")
                self._wait_for_ready(page_a, self.sys_a, "A")

                self.logger.info("Navigating to System B: %s", self.sys_b["url"])
                page_b.goto(self.sys_b["url"], wait_until="domcontentloaded")
                self._wait_for_ready(page_b, self.sys_b, "B")

                # --- Main loop: row by row ---
                for row_idx in range(start_row, self.total_rows):
                    display_idx = row_idx + 1  # 1-based for logging
                    self.logger.info("=" * 60)
                    self.logger.info("Processing row %d / %d", display_idx, self.total_rows)

                    try:
                        value = self._copy_from_a(page_a, row_idx)
                        if value is None:
                            self.logger.warning("Row %d: no value extracted from A, skipping", display_idx)
                            summary["failed"] += 1
                            summary["errors"].append(f"Row {display_idx}: empty value from A")
                            continue

                        self.logger.info("Row %d: copied from A -> '%s'", display_idx, value[:80])

                        if dry_run:
                            self.logger.info("Row %d: [DRY RUN] skipping paste to B", display_idx)
                        else:
                            self._paste_to_b(page_b, row_idx, value)
                            self.logger.info("Row %d: pasted to B", display_idx)

                        summary["completed"] += 1

                    except Exception as e:
                        self.logger.error("Row %d failed: %s", display_idx, e)
                        summary["failed"] += 1
                        summary["errors"].append(f"Row {display_idx}: {e}")
                        if self.screenshot_on_error:
                            self._take_error_screenshot(page_a, page_b, row_idx)

                    # Delay between rows
                    if self.delay > 0 and row_idx < self.total_rows - 1:
                        time.sleep(self.delay / 1000)

            finally:
                self.logger.info("=" * 60)
                self.logger.info(
                    "Transfer complete: %d success, %d failed, %d skipped",
                    summary["completed"],
                    summary["failed"],
                    summary["skipped"],
                )
                ctx_a.close()
                ctx_b.close()
                browser.close()

        # Save summary
        summary_path = self.output_dir / f"transfer_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        self.logger.info("Summary saved to %s", summary_path)

        return summary

    # -- Context creation ---------------------------------------------------

    def _create_context(self, browser, sys_config: dict):
        """Create a browser context with cookies pre-set."""
        context = browser.new_context()

        cookies = load_cookies(
            sys_config.get("cookies", []),
            get_domain_from_url(sys_config["url"]),
        )
        if cookies:
            context.add_cookies(cookies)
            self.logger.info("Added %d cookies for %s", len(cookies), sys_config["url"])

        # Set viewport if specified
        viewport = sys_config.get("viewport")
        if viewport:
            context.set_viewport_size(viewport)

        return context

    # -- Wait helpers -------------------------------------------------------

    def _wait_for_ready(self, page, sys_config: dict, label: str):
        """Wait for the page to be ready based on config."""
        wait_selector = sys_config.get("wait_selector")
        if wait_selector:
            self.logger.info("Waiting for '%s' on system %s ...", wait_selector, label)
            try:
                page.wait_for_selector(wait_selector, timeout=sys_config.get("wait_timeout_ms", 30000))
            except PlaywrightTimeoutError:
                self.logger.warning("Timeout waiting for '%s' on system %s", wait_selector, label)

        extra_wait = sys_config.get("extra_wait_ms", 0)
        if extra_wait:
            time.sleep(extra_wait / 1000)

    # -- Copy from A --------------------------------------------------------

    def _copy_from_a(self, page_a, row_idx: int) -> str | None:
        """
        Extract cell text from System A at the given row index.

        Steps:
        1. Locate the row element (nth matching row_selector)
        2. Optionally click the row to activate/focus it
        3. Find the target cell within the row
        4. Extract and return its text content
        """
        row_selector = self.sys_a["row_selector"]
        cell_selector = self.sys_a["cell_selector"]
        click_row = self.sys_a.get("click_row_before_copy", False)

        # Build full selector for this specific row
        # Strategy 1: Use nth() on the row selector, then find cell within
        rows = page_a.query_selector_all(row_selector)
        if row_idx >= len(rows):
            raise IndexError(f"Row {row_idx + 1} not found (only {len(rows)} rows available in A)")

        row_el = rows[row_idx]

        # Optionally click the row (some systems need a click to load row data)
        if click_row:
            row_el.click()
            click_wait = self.sys_a.get("click_wait_ms", 500)
            if click_wait:
                time.sleep(click_wait / 1000)
            # Re-query rows in case the DOM changed after click
            rows = page_a.query_selector_all(row_selector)
            if row_idx < len(rows):
                row_el = rows[row_idx]

        # Find the cell within the row
        cell_el = row_el.query_selector(cell_selector)
        if cell_el is None:
            # Try getting text directly from the row
            text = row_el.inner_text().strip()
            if text:
                return text
            return None

        # Extract text content
        text = cell_el.inner_text().strip()
        return text if text else None

    # -- Paste to B ---------------------------------------------------------

    def _paste_to_b(self, page_b, row_idx: int, value: str):
        """
        Paste the given value into System B at the corresponding row.

        Steps:
        1. Locate the row element in B (nth matching row_selector)
        2. Optionally click the row to activate it
        3. Find the target input field within the row
        4. Clear and fill the input with the value
        5. Optionally trigger submit/save
        """
        row_selector = self.sys_b["row_selector"]
        input_selector = self.sys_b["input_selector"]
        click_row = self.sys_b.get("click_row_before_paste", False)
        submit_selector = self.sys_b.get("submit_selector")
        paste_method = self.sys_b.get("paste_method", "fill")

        rows = page_b.query_selector_all(row_selector)
        if row_idx >= len(rows):
            raise IndexError(f"Row {row_idx + 1} not found (only {len(rows)} rows available in B)")

        row_el = rows[row_idx]

        # Optionally click the row
        if click_row:
            row_el.click()
            click_wait = self.sys_b.get("click_wait_ms", 500)
            if click_wait:
                time.sleep(click_wait / 1000)
            rows = page_b.query_selector_all(row_selector)
            if row_idx < len(rows):
                row_el = rows[row_idx]

        # Find the input element within the row
        input_el = row_el.query_selector(input_selector)
        if input_el is None:
            raise RuntimeError(
                f"Input element '{input_selector}' not found in B row {row_idx + 1}"
            )

        # Fill the value using the configured method
        for attempt in range(self.retry_count + 1):
            try:
                if paste_method == "fill":
                    input_el.fill(value)
                elif paste_method == "type":
                    input_el.click()
                    input_el.fill("")  # Clear first
                    input_el.type(value, delay=30)
                elif paste_method == "press_ctrl_v":
                    # Use clipboard paste (requires permissions)
                    page_b.evaluate(
                        "async (text) => { await navigator.clipboard.writeText(text); }",
                        value,
                    )
                    input_el.click()
                    input_el.press("Control+v")
                else:
                    input_el.fill(value)
                break
            except Exception as e:
                if attempt < self.retry_count:
                    self.logger.warning(
                        "Paste attempt %d failed for row %d: %s, retrying...",
                        attempt + 1, row_idx + 1, e,
                    )
                    time.sleep(1)
                else:
                    raise

        # Optionally click a submit/save button
        if submit_selector:
            submit_el = row_el.query_selector(submit_selector)
            if submit_el is None:
                submit_el = page_b.query_selector(submit_selector)
            if submit_el:
                submit_el.click()
                submit_wait = self.sys_b.get("submit_wait_ms", 1000)
                if submit_wait:
                    time.sleep(submit_wait / 1000)

    # -- Error handling -----------------------------------------------------

    def _take_error_screenshot(self, page_a, page_b, row_idx: int):
        """Save screenshots of both pages on error for debugging."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        for label, page in [("A", page_a), ("B", page_b)]:
            try:
                path = self.output_dir / f"error_row{row_idx + 1}_{label}_{timestamp}.png"
                page.screenshot(path=str(path), full_page=True)
                self.logger.info("Screenshot saved: %s", path)
            except Exception as e:
                self.logger.warning("Failed to take screenshot for %s: %s", label, e)


# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------

def load_config(config_path: str) -> dict:
    """Load and validate the JSON config file."""
    path = Path(config_path)
    if not path.exists():
        print(f"[FATAL] Config file not found: {config_path}")
        sys.exit(1)

    config = json.loads(path.read_text(encoding="utf-8"))

    # Validate required fields
    required = ["system_a", "system_b", "total_rows"]
    for field in required:
        if field not in config:
            print(f"[FATAL] Missing required config field: {field}")
            sys.exit(1)

    for sys_key in ["system_a", "system_b"]:
        sys_config = config[sys_key]
        for req in ["url", "row_selector", "cell_selector" if sys_key == "system_a" else "input_selector"]:
            if req not in sys_config:
                print(f"[FATAL] Missing required field in {sys_key}: {req}")
                sys.exit(1)

    return config


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Cross-system copy-paste transfer: A -> B row by row",
    )
    parser.add_argument(
        "--config", "-c",
        required=True,
        help="Path to the JSON config file",
    )
    parser.add_argument(
        "--start-row",
        type=int,
        default=0,
        help="Row index to start from (0-based, for resuming after interruption)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only read from A, do not write to B (for testing)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose (DEBUG) logging",
    )
    args = parser.parse_args()

    config = load_config(args.config)
    logger = setup_logging(config.get("log_file"), args.verbose)

    logger.info("Cross-System Copy-Paste Transfer")
    logger.info("  System A: %s", config["system_a"]["url"])
    logger.info("  System B: %s", config["system_b"]["url"])
    logger.info("  Total rows: %d", config["total_rows"])
    logger.info("  Start row: %d", args.start_row + 1)
    logger.info("  Dry run: %s", args.dry_run)
    logger.info("  Headless: %s", config.get("headless", False))
    logger.info("")

    transfer = CrossSystemTransfer(config, logger)
    summary = transfer.run(start_row=args.start_row, dry_run=args.dry_run)

    # Exit with error code if any rows failed
    if summary["failed"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
