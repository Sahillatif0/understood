"""Compare the actual Field Guide at desktop and mobile with inference disabled."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", required=True)
    parser.add_argument("--fixture", default="http://127.0.0.1:18018")
    parser.add_argument("--projects", default="http://127.0.0.1:18012")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--refined", action="store_true")
    parser.add_argument("--portfolio-lesson", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    expect.set_options(timeout=20000)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            record_video_dir=args.output / "motion",
        )
        origins = {}
        projects = []
        for url in (args.fixture, args.projects):
            rows = context.request.get(url + "/api/v1/repositories").json()
            assert all(not row["allow_remote_source"] for row in rows)
            origins.update({row["id"]: url for row in rows})
            projects.extend(rows)
        posts = []
        allowed = set()

        def forward(route):
            request = route.request
            path = request.url.removeprefix(args.web)
            clean = path.split("?", 1)[0]
            if path.split("?", 1)[0] == "/api/v1/repositories":
                route.fulfill(json=projects)
                return
            parts = path.split("/")
            origin = origins.get(parts[4], args.fixture) if len(parts) > 4 else args.fixture
            if request.method == "GET":
                if path == "/api/v1/experience/settings":
                    assert not context.request.get(origin + path).json()["source_sharing"]
                route.fulfill(response=context.request.get(origin + path, timeout=30000))
            elif request.method == "POST" and clean in allowed:
                posts.append(path)
                allowed.remove(clean)
                answer = context.request.post(origin + clean, timeout=30000)
                assert answer.ok and answer.json()["cached"]
                assert answer.json()["diagnostics"]["generation_attempts"] == 0
                route.fulfill(response=answer)
            else:
                posts.append(path)
                route.abort()

        context.route(args.web + "/api/v1/**", forward)
        page = context.new_page()
        page.goto(args.web, wait_until="networkidle")
        picker = page.get_by_role("combobox", name="Project", exact=True)
        nav = page.get_by_role("navigation", name="Project navigation")

        def tab(name):
            nav.get_by_role("button", name=name, exact=True).click()

        def screenshot(name):
            for label, width, height in (("desktop", 1440, 900), ("mobile", 390, 844)):
                page.set_viewport_size({"width": width, "height": height})
                page.emulate_media(reduced_motion="reduce" if label == "mobile" else "no-preference")
                page.evaluate("scrollTo(0, 0)")
                page.screenshot(path=args.output / f"{name}-{label}.png")
                if args.refined:
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
            page.set_viewport_size({"width": 1440, "height": 900})
            page.emulate_media(reduced_motion="no-preference")

        picker.select_option(label="Field Notes")
        for title in ("Today", "Understand", "Changes", "Knowledge"):
            tab(title)
            page.get_by_text("Comparing indexed snapshots…", exact=True).wait_for(state="hidden")
            page.get_by_text("Reading indexed project evidence…", exact=True).wait_for(state="hidden")
            screenshot(title.lower())
        tab("Today")
        page.get_by_role("button", name="Open guided lesson").click()
        heading = page.get_by_role("heading", name="Start with two entries")
        expect(heading).to_be_visible()
        page.get_by_role("button", name="Earlier rule", exact=True).click()
        page.get_by_text("Show how we know", exact=True).click()
        page.get_by_role("button", name="Open earlier source").click()
        dialog = page.get_by_role("dialog", name="Earlier source")
        expect(dialog).to_be_visible()
        expect(dialog.get_by_text("if note['archived']", exact=False)).to_be_visible()
        page.keyboard.press("Escape")
        expect(dialog).to_have_count(0)
        screenshot("field-notes-lesson")

        for name in ("MyPortfolio", "TuraVil", "Understood", "Workshop Ledger", "Lantern Library"):
            if name not in {row["name"] for row in projects}:
                continue
            picker.select_option(label=name)
            tab("Understand")
            expect(page.get_by_role("region", name="Learn this project")).to_be_visible()
            page.wait_for_load_state("networkidle")
            if name == "MyPortfolio":
                page.get_by_text("Explore possible features with AI", exact=True).click()
                if args.portfolio_lesson:
                    project = next(row for row in projects if row["name"] == name)
                    root = f"/api/v1/repositories/{project['id']}/versions/{project['latest_version']['id']}"
                    cache = context.request.get(origins[project["id"]] + root + "/intelligence/project").json()["interpretation"]
                    assert cache["cached"] and cache["usage"]["requests"] == 0
                    proposal = next(item for item in cache["data"]["proposals"] if item["name"] == "Explore projects")
                    allowed.add(root + "/questions/proposals/" + proposal["id"])
                    proposal_panel = page.locator("section.fg-journey").filter(
                        has=page.get_by_role("heading", name=proposal["name"], exact=True)
                    ).first
                    proposal_panel.get_by_role("button", name="Teach me how it works").click()
                    lesson = proposal_panel.get_by_role("region", name="Teaching from this answer")
                    expect(lesson).to_be_visible()
                    lesson.get_by_text("See all steps", exact=True).first.click()
                    lesson.get_by_role("button", name="Step 2", exact=True).first.focus()
                    page.keyboard.press("Enter")
                    expect(lesson.get_by_role("button", name="Step 2", exact=True).first).to_have_attribute("aria-current", "step")
                    lesson.get_by_label("Answer explanation depth").select_option("technical")
                    lesson.screenshot(path=args.output / "myportfolio-teaching.png")
            else:
                project = next(row for row in projects if row["name"] == name)
                root = f"/api/v1/repositories/{project['id']}/versions/{project['latest_version']['id']}"
                doc = context.request.get(origins[project["id"]] + root + "/intelligence/project").json()
                candidates = doc["data"]["features"]
                chosen = next(
                    (item for item in candidates if name != "Understood" or "repositories" in item["name"]),
                    None,
                )
                if chosen:
                    page.get_by_role("combobox", name="Explore a capability").select_option(label=chosen["name"])
                    journey = page.get_by_role("region", name="Follow this feature")
                    expect(journey).to_be_visible()
                    if args.refined:
                        depth = journey.get_by_label("Journey explanation depth")
                        for value in ("simple", "detailed", "technical", "simple"):
                            depth.select_option(value)
                            expect(depth).to_have_value(value)
                        step = journey.get_by_role("button", name="Next stop")
                        if step.count():
                            step.focus()
                            page.keyboard.press("Enter")
                        if name == "TuraVil":
                            gate = journey.get_by_role("button", name="Check the delivery setup")
                            expect(gate).to_be_visible()
                            gate.click()
                            journey.get_by_text("Try the settings check", exact=True).click()
                            setting = journey.get_by_role("checkbox", name="CONTACT_TO_EMAIL")
                            setting.uncheck()
                            expect(journey.get_by_text("Stop before sending", exact=True)).to_be_visible()
                            setting.check()
                            expect(journey.get_by_text("Attempt the request", exact=True)).to_be_visible()
                            expect(journey.get_by_text("cannot confirm delivery", exact=False)).to_be_visible()
                            journey.screenshot(path=args.output / "turavil-settings.png")
                        if name == "Workshop Ledger":
                            fold = journey.get_by_text("Try adding two piles", exact=True)
                            expect(fold).to_be_visible()
                            fold.click()
                            journey.get_by_label("Items in the second pile").select_option("6")
                            expect(journey.get_by_text("9 items", exact=True)).to_be_visible()
                        if name == "Lantern Library":
                            expect(journey.get_by_text("caller gets the result", exact=False)).to_be_visible()
                            play = journey.get_by_role("button", name="Play walkthrough")
                            play.click()
                            journey.get_by_role("button", name="Pause walkthrough").click()
                            expect(play).to_be_visible()
                            journey.get_by_role("button", name="Next stop").click()
                            journey.get_by_label("Journey explanation depth").select_option("technical")
                            expect(journey.get_by_text("showShelf → findShelf", exact=False)).to_be_visible()
                            page.set_viewport_size({"width": 390, "height": 844})
                            page.emulate_media(reduced_motion="reduce")
                            assert journey.locator("[aria-current='step'] .fg-lesson-emblem").evaluate(
                                "(el) => getComputedStyle(el).animationName === 'none'"
                            )
            screenshot(name.lower().replace(" ", "-"))

        assert len(posts) == int(args.portfolio_lesson), posts
        page.wait_for_load_state("networkidle")
        context.unroute_all(behavior="wait")
        (args.output / "browser.json").write_text(
            json.dumps({"projects": [row["name"] for row in projects], "browser_posts": posts}),
            "utf-8",
        )
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
