"""Run against a freshly migrated, disposable Understood stack. No API mocking."""

import argparse
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def verify(url, chromium):
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=chromium)
        page = browser.new_page(viewport={"width": 390, "height": 844}, accept_downloads=True)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url, wait_until="domcontentloaded")
        expect(page.get_by_role("button", name="Open booking rules demo")).to_be_visible()
        capture = os.getenv("UNDERSTOOD_BETA_CAPTURE_DIR")
        if capture:
            Path(capture).mkdir(parents=True, exist_ok=True)
            page.set_viewport_size({"width": 1440, "height": 900})
            page.screenshot(path=Path(capture) / "start.png")
            page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_role("button", name="Open booking rules demo").click()
        expect(page.get_by_role("textbox", name="Ask a question about this repository")).to_be_visible(timeout=30000)
        page.get_by_role("button", name="Review sample rules").click()
        watch = page.get_by_role("region", name="Tracked Rules")
        expect(watch).to_be_visible(timeout=30000)
        watch.get_by_role("button", name="Load sample rules").click()
        expect(watch.get_by_role("article")).to_have_count(2)
        page.get_by_role("button", name="Index sample update").click()
        expect(page.get_by_text("Sample update indexed.", exact=False)).to_be_visible(timeout=30000)
        watch.get_by_role("button", name="Compare all with latest").click()
        cutoff = watch.get_by_role("article").filter(has_text="Bookings must be made")
        size = watch.get_by_role("article").filter(has_text="Party size must")
        expect(cutoff.get_by_text("Needs review", exact=True)).to_be_visible()
        expect(size.get_by_text("Evidence unchanged · reanchored", exact=True)).to_be_visible()
        expect(watch.get_by_text("1 needs review", exact=True)).to_be_visible()
        expect(watch.get_by_text("Evidence unchanged", exact=False).first).to_be_visible()
        if capture:
            page.set_viewport_size({"width": 1440, "height": 980})
            page.evaluate("window.scrollTo(0, 0)")
            page.screenshot(path=Path(capture) / "watch-overview.png")
            page.set_viewport_size({"width": 390, "height": 844})
            cutoff.get_by_text("Show comparison evidence").click()
        size.get_by_text("Show matched evidence").click()
        expect(size.get_by_text("Matched excerpt · Lines 9–11", exact=True)).to_be_visible()
        for width in (320, 390, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            if capture and width in (390, 1440):
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=Path(capture) / f"watch-{width}.png", full_page=True)
        page.reload(wait_until="domcontentloaded")
        watch.get_by_role("button", name="Compare all with latest").click()
        expect(cutoff.get_by_text("Needs review", exact=True)).to_be_visible()
        cutoff.get_by_role("button", name="Review newer snapshot").click()
        cutoff.get_by_label("Review outcome").select_option("changed")
        cutoff.get_by_role("textbox", name="Expected behavior", exact=True).fill(
            "Bookings must be requested at least 30 minutes in advance."
        )
        cutoff.get_by_role("textbox", name="Example input and expected outcome").fill(
            "A request 45 minutes before the appointment is accepted."
        )
        cutoff.get_by_label("Start line").fill("3")
        cutoff.get_by_label("End line").fill("7")
        cutoff.get_by_role("button", name="Preview evidence").click()
        cutoff.get_by_role("checkbox").check()
        cutoff.get_by_role("button", name="Save reviewed revision").click()
        reviewed = watch.get_by_role("article").filter(has_text="Bookings must be requested")
        expect(reviewed.get_by_text("Approved source and history (2)")).to_be_visible()
        with page.expect_download() as download:
            reviewed.get_by_role("button", name="Export Markdown").click()
        markdown = Path(download.value.path()).read_text(encoding="utf-8")
        assert "bookingCutoffMinutes = 30" in markdown
        assert "minutesBefore >= 60" in markdown
        assert "Behavior change confirmed" in markdown
        expect(watch.get_by_role("article")).to_have_count(2)
        assert not errors, errors
        browser.close()
        print("Real stack: first run → demo → index → compare → review → export passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:3000")
    parser.add_argument("--chromium")
    args = parser.parse_args()
    verify(args.url, args.chromium)
