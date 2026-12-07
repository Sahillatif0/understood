"""Exercise Batch A against the indexed provider-disabled Field Notes fixture."""

import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", default="http://127.0.0.1:13019")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--all-pages", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    expect.set_options(timeout=20000)
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        requests = []
        errors = []
        page.on(
            "request", lambda request: requests.append((request.method, request.url))
        )
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(args.web, wait_until="networkidle")
        settings = page.request.get(f"{args.web}/api/v1/experience/settings").json()
        assert settings["source_sharing"] is False
        repositories = page.request.get(f"{args.web}/api/v1/repositories").json()
        repo = next(item for item in repositories if item["name"] == "Field Notes")
        base = f"{args.web}/api/v1/repositories/{repo['id']}/versions"
        target = repo["latest_version"]["id"]
        comparison = page.request.get(f"{base}/{target}/development").json()
        lesson = next(
            group["teaching"] for group in comparison["groups"] if group.get("teaching")
        )
        assert lesson["experience"]["after"]["revision_id"] == target
        assert (
            lesson["experience"]["before"]["revision_id"] == comparison["baseline_id"]
        )
        unchanged = page.request.get(f"{base}/{target}/development?baseline={target}")
        assert unchanged.ok
        assert not any(group.get("teaching") for group in unchanged.json()["groups"])
        if args.all_pages:
            page.get_by_role("button", name="Skip", exact=True).click()
        page.get_by_role("button", name="Open guided lesson").click()
        expect(page.get_by_role("heading", name=lesson["title"])).to_be_focused()
        expect(page.get_by_text("Step 1 of 3")).to_be_visible()
        page.screenshot(
            path=args.output / "first-useful-explanation.png", animations="disabled"
        )
        page.get_by_role("button", name="Next step").focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("heading", name="Apply the rule")).to_be_focused()
        expect(page.get_by_text("Step 2 of 3")).to_be_visible()
        depth = page.get_by_label("Explanation depth", exact=True)
        depth.select_option("detailed")
        expect(page.get_by_text("A predicate is a test.", exact=False)).to_be_visible()
        depth.select_option("technical")
        expect(page.get_by_text("not note['archived']", exact=False)).to_be_visible()
        expect(page.get_by_text("Step 2 of 3")).to_be_visible()
        page.get_by_text("Try a prediction", exact=True).click()
        page.get_by_role("button", name="Returned", exact=True).click()
        expect(page.get_by_role("status").filter(has_text="Correct.")).to_be_visible()
        page.get_by_role("button", name="Earlier rule").click()
        page.get_by_role("button", name="Returned", exact=True).click()
        expect(page.get_by_role("status").filter(has_text="left out")).to_be_visible()
        page.get_by_role(
            "checkbox", name="Sample entry has archived set to true"
        ).check()
        page.get_by_role("button", name="Returned", exact=True).click()
        expect(page.get_by_role("status").filter(has_text="Correct.")).to_be_visible()
        page.get_by_text("Show how we know", exact=True).click()
        trigger = page.get_by_role("button", name="Open earlier source")
        trigger.click()
        dialog = page.get_by_role("dialog", name="Earlier source")
        expect(dialog).to_contain_text("if note['archived']")
        page.screenshot(path=args.output / "earlier-source.png", animations="disabled")
        page.keyboard.press("Escape")
        expect(trigger).to_be_focused()
        with page.expect_response(lambda r: f"/{target}/files/" in r.url):
            page.get_by_role("button", name="Open selected source").click()
        expect(page.get_by_role("dialog")).to_contain_text("if not note['archived']")
        page.get_by_role("button", name="Close source").click()
        for width in (1440, 1280, 390, 320):
            page.set_viewport_size({"width": width, "height": 900})
            assert page.evaluate(
                "document.documentElement.scrollWidth <= innerWidth"
            ), width
            page.screenshot(
                path=args.output / f"story-{width}.png", animations="disabled"
            )
        page.emulate_media(reduced_motion="reduce")
        assert (
            page.locator(".fg-teaching-entry [data-kept]").first.evaluate(
                "(node) => getComputedStyle(node).animationName"
            )
            == "none"
        )
        page.get_by_role("button", name="Back to briefing").click()
        page.get_by_role("button", name="Resume guided lesson").click()
        expect(page.get_by_text("Step 2 of 3")).to_be_visible()
        page.get_by_role("button", name="Investigate technically").click()
        if lesson.get("capability_id"):
            expect(page.locator(".fg-player")).to_be_visible()
        else:
            expect(page.get_by_role("heading", name="Project overview")).to_be_visible()
        if args.all_pages:
            nav = page.get_by_role("navigation", name="Project navigation")
            page.locator("#advanced > summary").click()
            expect(page.locator("#advanced .react-flow")).to_be_visible()
            page.set_viewport_size({"width": 1440, "height": 900})
            page.locator("#advanced .react-flow").screenshot(
                path=args.output / "technical-architecture.png", animations="disabled"
            )
            nav.get_by_role("button", name="Changes", exact=True).click()
            wrap = page.get_by_role("button", name="Wrap source lines")
            expect(wrap).to_have_attribute("aria-pressed", "true")
            wrap.click()
            expect(wrap).to_have_attribute("aria-pressed", "false")
            wrap.click()
            page.get_by_role("button", name="Compare rules in a lesson").click()
            expect(page.get_by_text("Step 2 of 3")).to_be_visible()
            page.get_by_role("button", name="Back to Changes").click()
            nav.get_by_role("button", name="Knowledge", exact=True).click()
            page.get_by_role("button", name="Study the filter rule").click()
            expect(page.get_by_text("Step 2 of 3")).to_be_visible()
            page.get_by_role("button", name="Back to Knowledge").click()
            for tab in ("Changes", "Knowledge", "Today"):
                nav.get_by_role("button", name=tab, exact=True).click()
                for width in (1440, 1280, 390, 320):
                    page.set_viewport_size({"width": width, "height": 900})
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= innerWidth"
                    ), (tab, width)
                    page.screenshot(path=args.output / f"{tab.lower()}-{width}.png")
            page.get_by_text("Settings", exact=True).click()
            default_depth = page.get_by_label("Default explanation depth", exact=True)
            expect(default_depth).to_have_value("simple")
            default_depth.select_option("detailed")
            page.reload(wait_until="networkidle")
            page.get_by_text("Settings", exact=True).click()
            expect(default_depth).to_have_value("detailed")
        assert not [item for item in requests if item[0] == "POST"], requests
        assert not errors, errors
        print(
            "Indexed lesson, depth, prediction, historical source, focus, resume and motion passed. Zero POST requests."
        )
        browser.close()


if __name__ == "__main__":
    main()
