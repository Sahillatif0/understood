"""Verify desktop overflow and keyboard focus using the prepared offline fixture."""

import argparse
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--web", default="http://127.0.0.1:13018")
parser.add_argument(
    "--output", type=Path, default=Path("test-results/field-guide/scoped")
)
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=True)
long_label = "IndexedConceptWithAnUninterruptedLabel" * 5

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900})

    def offline(route):
        request = route.request
        path = urlsplit(request.url).path
        if request.method != "GET":
            assert path.endswith("/activity"), path
            return route.continue_()
        if path.endswith("/concepts"):
            response = route.fetch()
            payload = response.json()
            concept = next(
                item for item in payload["concepts"] if item["id"] != "comprehensions"
            )
            concept["name"] = long_label
            return route.fulfill(json=payload)
        return route.continue_()

    def focus_visible(locator):
        expect(locator).to_be_focused()
        assert locator.evaluate(
            "(element) => element.matches(':focus-visible') && "
            "getComputedStyle(element).outlineStyle !== 'none'"
        )

    page.route("**/api/v1/**", offline)
    page.goto(args.web)
    page.get_by_role("button", name="Changes", exact=True).click()
    baseline = page.get_by_label("Compare against")
    value = (
        baseline.locator('option[value]:not([value=""])')
        .filter(has_text="e27b9ba02c")
        .get_attribute("value")
    )
    baseline.select_option(value)
    expect(
        page.get_by_role("heading", name="Reversed the published filter")
    ).to_be_visible()

    toggle = page.get_by_role("button", name="Wrap source lines", exact=True).first
    before = page.locator('.fg-code-note[data-side="before"] pre').first
    after = page.locator('.fg-code-note[data-side="after"] pre').first
    expect(before).to_contain_text('if note["published"]')
    expect(after).to_contain_text('if not note["published"]')
    for width in (1440, 1280):
        page.set_viewport_size(
            {"width": width, "height": 900 if width == 1440 else 800}
        )
        for excerpt in (before, after):
            assert excerpt.evaluate(
                "(element) => element.scrollWidth <= element.clientWidth + 1"
            )
        page.locator(".fg-before-after").first.scroll_into_view_if_needed()
        page.screenshot(
            path=args.output / f"wrapped-{width}.png", animations="disabled"
        )

    toggle.focus()
    page.keyboard.press("Space")
    focus_visible(toggle)
    expect(before).to_have_attribute("data-wrap", "false")
    expect(after).to_have_attribute("data-wrap", "false")
    assert after.locator("code").first.evaluate(
        "(element) => getComputedStyle(element).whiteSpace === 'pre'"
    )
    assert after.evaluate("(element) => element.scrollWidth > element.clientWidth")
    page.keyboard.press("Tab")
    focus_visible(before)
    page.keyboard.press("Shift+Tab")
    focus_visible(toggle)
    page.keyboard.press("Space")
    expect(after).to_have_attribute("data-wrap", "true")

    page.get_by_role("button", name="Knowledge", exact=True).click()
    page.get_by_role("button", name="Comprehensions", exact=True).first.click()
    atlas = page.locator(".fg-atlas ul")
    label = atlas.get_by_role("button", name=long_label, exact=True)
    expect(label).to_be_visible()
    for width in (1440, 1280):
        page.set_viewport_size(
            {"width": width, "height": 900 if width == 1440 else 800}
        )
        assert atlas.evaluate("(list) => list.scrollWidth <= list.clientWidth")
        assert label.locator("span").evaluate(
            "(item) => item.scrollWidth <= item.clientWidth + 1"
        )
    first = atlas.get_by_role("button").first
    first.focus()
    page.keyboard.press("Tab")
    focus_visible(atlas.get_by_role("button").nth(1))
    page.keyboard.press("Shift+Tab")
    focus_visible(first)
    page.screenshot(path=args.output / "atlas-keyboard-1280.png", animations="disabled")
    browser.close()
print("Desktop wraps, atlas overflow, and visible keyboard traversal passed.")
