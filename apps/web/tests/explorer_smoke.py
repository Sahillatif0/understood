"""Exercise the workspace and V3 source views with a public GitHub snapshot."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

origin = os.getenv("UNDERSTOOD_WEB_TEST_ORIGIN", "http://127.0.0.1:3000")
artifacts = Path(os.getenv("UNDERSTOOD_BROWSER_ARTIFACTS", "test-results"))
artifacts.mkdir(parents=True, exist_ok=True)

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(origin, wait_until="domcontentloaded", timeout=120_000)
    expect(page.get_by_role("banner")).to_contain_text("Understood")
    page.wait_for_function(
        "document.querySelector('select[aria-label=Project]') || "
        "document.querySelector('input[type=url]')",
        timeout=90_000,
    )
    picker = page.get_by_label("Project", exact=True)
    if picker.count() and picker.get_by_role("option", name="pallets/itsdangerous").count():
        picker.select_option(label="pallets/itsdangerous")
    else:
        if picker.count():
            page.get_by_role("button", name="Import project", exact=True).click()
        page.get_by_label("GitHub URL").fill("https://github.com/pallets/itsdangerous")
        page.get_by_role("button", name="Import repository", exact=True).click()
    expect(page.get_by_role("heading", name="Today", exact=True)).to_be_visible(timeout=90_000)
    expect(page.get_by_role("heading", name="Worth understanding")).to_be_visible(timeout=90_000)
    page.screenshot(path=artifacts / "today-desktop.png", full_page=True)
    page.get_by_role("button", name="Understand", exact=True).click()
    expect(page.get_by_role("heading", name="Project overview")).to_be_visible(timeout=30_000)
    page.get_by_text("Architecture and source", exact=True).click()
    expect(page.get_by_role("heading", name="Logical architecture")).to_be_visible()
    page.get_by_role("button", name="Core implementation", exact=True).click()
    expect(page.get_by_role("heading", name="Core implementation", exact=True)).to_be_visible()
    page.locator("section").filter(
        has=page.get_by_role("heading", name="Capabilities", exact=True)
    ).get_by_role("list").get_by_role("button").first.click()
    page.get_by_label("Walkthrough focus").select_option("Serializer.loads")
    expect(page.get_by_role("heading", name="Implementation walkthrough")).to_be_visible()
    if page.get_by_role("button", name="Technical", exact=True).count():
        page.get_by_role("button", name="Technical", exact=True).click()
        page.get_by_role("button", name="Simple", exact=True).click()
    page.get_by_role("button", name="Back to capabilities", exact=True).click()
    page.get_by_role("button", name="Open project documentation", exact=True).click()
    expect(page.locator("#advanced")).to_have_attribute("open", "")
    page.get_by_role("button", name="Changes", exact=True).click()
    expect(page.get_by_label("Compare against")).to_be_visible()
    expect(page.locator("a[href*='github.com/pallets/itsdangerous/commit/']").first).to_be_visible(
        timeout=90_000
    )
    page.get_by_role("button", name="Knowledge", exact=True).click()
    expect(page.get_by_role("button", name="Open optional practice")).to_be_visible()
    page.get_by_role("button", name="Today", exact=True).click()
    page.set_viewport_size({"width": 390, "height": 844})
    page.screenshot(path=artifacts / "today-mobile.png", full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert not errors, errors
    browser.close()
