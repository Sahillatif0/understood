"""Exercise the local Next.js explorer with a real API and worker."""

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
    page.goto(origin)
    expect(page.get_by_label("GitHub URL")).to_be_visible()
    page.get_by_label("GitHub URL").fill("https://github.com/pallets/itsdangerous")
    page.get_by_role("button", name="Import repository", exact=True).click()
    expect(page.get_by_role("heading", name="itsdangerous", exact=True)).to_be_visible(
        timeout=45_000
    )
    expect(page.get_by_role("button", name="Architecture", exact=True)).to_be_visible(
        timeout=90_000
    )
    expect(page.get_by_role("status").filter(has_text="Complete")).to_be_visible(timeout=90_000)
    file = page.get_by_role("button", name="src/itsdangerous/signer.py", exact=True)
    page.get_by_label("Folder prefix").fill("src/itsdangerous")
    expect(file).to_be_visible()
    expect(page.locator(".react-flow__node").first).to_be_visible(timeout=30_000)
    page.screenshot(path=artifacts / "explorer-desktop.png", full_page=True)
    file.click()
    expect(page.locator("pre")).to_contain_text("Signer")
    page.set_viewport_size({"width": 390, "height": 844})
    page.screenshot(path=artifacts / "explorer-mobile.png", full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.get_by_role("button", name="Search", exact=True).click()
    page.get_by_label("Search terms").fill("Signer")
    page.locator("form").get_by_role("button", name="Search", exact=True).click()
    expect(page.locator("article pre").first).to_be_visible()
    page.get_by_role("button", name="Learn", exact=True).click()
    expect(page.get_by_role("button", name="Functions", exact=True)).to_be_visible()
    page.get_by_role("button", name="Generate assessment").click()
    page.get_by_role("radio").first.check()
    with page.expect_response(lambda response: response.url.endswith("/attempts")) as result:
        page.get_by_role("button", name="Submit answer").click()
    assert result.value.ok, result.value.text()
    attempt = result.value.json()
    persisted = page.request.get(f"{origin}/api/v1/attempts/{attempt['attempt_id']}/evaluation")
    assert persisted.ok and persisted.json() == attempt
    expect(page.get_by_role("heading", name="Review schedule")).to_be_visible()
    expect(page.get_by_role("heading", name="Recent attempts")).to_be_visible()
    page.screenshot(path=artifacts / "practice-desktop.png", full_page=True)
    assert not errors, errors
    browser.close()
