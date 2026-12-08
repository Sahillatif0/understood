"""Chromium against production endpoints with scoped offline text and image transports."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", default="http://127.0.0.1:13025")
    parser.add_argument("--api", default="http://127.0.0.1:18019")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    expect.set_options(timeout=15000)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1440, "height": 900}, record_video_dir=args.output / "motion"
        )
        repositories = context.request.get(args.api + "/api/v1/repositories").json()
        lantern = next(repo for repo in repositories if repo["name"] == "Lantern Library")
        other = next(repo for repo in repositories if repo["name"] == "Field Notes")
        base = f"/api/v1/repositories/{lantern['id']}"
        version = lantern["latest_version"]["id"]
        question = f"{base}/versions/{version}/questions"
        image = f"{base}/versions/{version}/teaching/illustrations"
        posts = []
        answers = []
        images = []

        def local_only(route):
            req = route.request
            path = req.url.removeprefix(args.web)
            if req.method == "GET":
                route.fulfill(response=context.request.get(args.api + path))
            elif req.method == "POST" and path in {question, image}:
                posts.append(path)
                response = context.request.post(args.api + path, data=req.post_data_json)
                if path == question and response.ok:
                    answers.append(response.json())
                elif path == image:
                    body = {k: v for k, v in response.json().items() if k != "png_base64"}
                    images.append({"status": response.status, **body})
                route.fulfill(response=response)
            else:
                route.abort()

        context.route(args.web + "/api/v1/**", local_only)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(args.web, wait_until="networkidle")
        page.get_by_role("combobox", name="Project", exact=True).select_option(label="Lantern Library")
        page.get_by_role("navigation", name="Project navigation").get_by_role(
            "button", name="Understand", exact=True
        ).click()
        page.get_by_role("combobox", name="Explore a capability").select_option(index=1)
        page.get_by_text("Ask about this capability", exact=True).click()
        prompt = page.get_by_role("textbox", name="Question").last
        prompt.fill("Show me what happens when showShelf looks up a missing shelf name.")
        submit = page.get_by_role("button", name="Find answer", exact=True).last
        submit.click()
        story = page.locator(".fg-director-story")
        expect(page.get_by_role("heading", name="From shelf name to reading list")).to_be_visible()
        expect(story.get_by_role("button", name="Play walkthrough")).to_have_count(0)
        story.scroll_into_view_if_needed()
        page.screenshot(path=args.output / "story-desktop.png")
        story.get_by_role("button", name="Look up the name → Check the catalog").focus()
        page.keyboard.press("Enter")
        expect(story.get_by_text("The catalog looks for that shelf name", exact=False)).to_be_visible()
        story.get_by_role("button", name="No match → Shelf missing").scroll_into_view_if_needed()
        page.screenshot(path=args.output / "story-branch-desktop.png")
        story.get_by_role("button", name="Name found → Send the book list").click()
        expect(story.get_by_text("A known shelf gets its list of books back.", exact=True)).to_be_visible()
        story.get_by_role("button", name="Check the catalog", exact=True).click()
        story.get_by_role("button", name="No match → Shelf missing").click()
        expect(story.get_by_text("An unfamiliar shelf name", exact=False)).to_be_visible()
        lesson = page.get_by_role("region", name="Teaching from this answer")
        depth = lesson.get_by_label("Answer explanation depth")
        for value in ("detailed", "technical", "simple", "technical"):
            depth.select_option(value)
            expect(story.get_by_role("button", name="Shelf missing")).to_have_attribute(
                "aria-current", "step"
            )
        expect(story.get_by_text("HTTP 404", exact=False)).to_be_visible()
        story.get_by_role("button", name="src/shelves.ts", exact=False).first.click()
        inspector = page.get_by_role("complementary", name="Synchronized source inspector")
        expect(inspector.get_by_text("Unknown shelf", exact=False)).to_be_visible()
        inspector.get_by_role("button", name="Close source inspector").click()
        experiment = page.get_by_role("region", name="Add up books from two sample shelves")
        experiment.get_by_role("checkbox", name="Moon").uncheck()
        expect(experiment.get_by_role("status")).to_have_text("4 = 4")
        depth.select_option("detailed")
        expect(experiment.get_by_role("checkbox", name="Moon")).not_to_be_checked()
        experiment.get_by_role("button", name="Reset example").click()
        expect(experiment.get_by_role("status")).to_have_text("2 + 4 = 6")
        experiment.get_by_role("button", name="Show reasoning").click()
        expect(experiment.get_by_text("Unchecked items contribute nothing.", exact=False)).to_be_visible()
        assert posts == [question], posts
        page.set_viewport_size({"width": 390, "height": 844})
        page.emulate_media(reduced_motion="reduce")
        story.scroll_into_view_if_needed()
        assert story.locator(".fg-director-arrival").evaluate(
            "(el) => getComputedStyle(el).animationName === 'none'"
        )
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.screenshot(path=args.output / "story-mobile.png")

        lesson = page.get_by_role("region", name="Teaching from this answer")
        lesson.get_by_text("Illustrate the analogy", exact=True).click()
        brief = lesson.get_by_label("Illustration description")
        manual = lesson.get_by_role("button", name="Generate illustration")
        expect(brief).to_have_value("")
        expect(manual).to_be_disabled()
        lesson.get_by_role("checkbox", name="Send this description to OpenAI Images").check()
        brief.fill("A summer storm outside a library window.")
        manual.click()
        expect(lesson.get_by_text("The illustration could not be generated.")).to_be_visible()
        expect(story).to_be_visible()
        brief.fill("Draw books above a small catalog drawer.")
        manual.click()
        picture = lesson.get_by_role("img", name="Concept illustration requested:", exact=False)
        expect(picture).to_be_visible()
        assert picture.evaluate("(img) => img.naturalWidth") == 1024
        expect(lesson.get_by_text("Generated concept illustration")).to_be_visible()
        manual.click()
        expect(lesson.get_by_text("Saved illustration")).to_be_visible()
        picture.scroll_into_view_if_needed()
        page.screenshot(path=args.output / "illustration-mobile.png")
        submit.click()
        expect(page.get_by_text("Saved answer", exact=False)).to_be_visible()
        assert answers[1]["cached"] and answers[1]["diagnostics"]["generation_attempts"] == 0
        assert [item["status"] for item in images] == [502, 200, 200]
        assert [item.get("physical_requests") for item in images[1:]] == [1, 0]
        assert posts == [question, image, image, image, question], posts
        assert not errors, errors

        same_brief = {"brief": "Draw books above a small catalog drawer.", "consent": True}
        other_base = f"/api/v1/repositories/{other['id']}/versions"
        denied = context.request.post(args.api + other_base + f"/{version}/teaching/illustrations", data=same_brief)
        assert denied.status == 404, denied.text()
        own = other["latest_version"]["id"]
        denied = context.request.post(args.api + other_base + f"/{own}/teaching/illustrations", data=same_brief)
        assert denied.status == 403, denied.text()
        consent_endpoint = args.api + base + "/source-sharing"
        assert context.request.put(
            consent_endpoint, data={"enabled": False, "authorized": False}
        ).ok
        try:
            denied = context.request.post(args.api + image, data=same_brief)
            assert denied.status == 403, denied.text()
        finally:
            assert context.request.put(consent_endpoint, data={"enabled": True, "authorized": True}).ok
        (args.output / "browser.json").write_text(
            json.dumps({"posts": posts, "answers": answers, "images": images}, indent=2), "utf-8"
        )
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
