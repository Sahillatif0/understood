"""Check the indexed booking demo after beta_demo_browser.py."""

import argparse

from playwright.sync_api import expect, sync_playwright


VIEWS = {
    "tab=Dashboard": ".dash-board",
    "atlas=ask": ".ask-composer",
    "atlas=features": ".capability-map",
    "atlas=system": "#atlas-panel-system h2",
    "atlas=briefing": ".fg-brief-compare",
    "tab=Understand": ".fg-understand h1",
    "tab=Changes": ".fg-change-date",
    "tab=Watch": ".watch-toolbar",
    "tab=Knowledge": ".learn-mode",
}


def verify(browser, url, theme):
    page = browser.new_page(color_scheme=theme, reduced_motion="reduce")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    for query, selector in VIEWS.items():
        page.goto(f"{url}/?{query}", wait_until="domcontentloaded")
        expect(page.locator(selector).first).to_be_visible()
        expect(page.locator(".studio")).to_have_attribute("data-theme", theme)
        for width in (320, 390, 768, 1280):
            page.set_viewport_size({"width": width, "height": 800})
            overflow = page.evaluate("""async () => {
                await document.fonts.ready;
                await new Promise(requestAnimationFrame);
                return document.documentElement.scrollWidth - innerWidth;
            }""")
            assert overflow <= 1, (theme, query, width, overflow)
            if query == "tab=Changes":
                assert page.locator(selector).first.bounding_box()["x"] >= 0
            if query == "atlas=ask":
                expect(page.locator(".workbench-atlas-tabs")).to_be_hidden()
            if query in ("atlas=features", "atlas=system"):
                tabs = page.get_by_role("tablist", name="Repository atlas views")
                # A late project response can move the entire row between browser calls.
                positions = tabs.get_by_role("tab").evaluate_all(
                    "tabs => tabs.map(tab => tab.getBoundingClientRect().top)"
                )
                assert len(positions) == 3 and len(set(positions)) == 1, (
                    theme, query, width, positions
                )
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    args = parser.parse_args()
    with sync_playwright() as runner:
        chromium = runner.chromium.launch()
        for mode in ("light", "dark"):
            verify(chromium, f"http://127.0.0.1:{args.port}", mode)
        chromium.close()
    print("Nine workspace views passed at four widths in light and dark mode.")
