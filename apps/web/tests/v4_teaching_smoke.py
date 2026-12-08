"""Exercise Batch A against the indexed provider-disabled Field Notes fixture."""

import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", default="http://127.0.0.1:13019")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--all-pages", action="store_true")
    parser.add_argument("--adaptive", action="store_true")
    parser.add_argument("--project-teaching", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    expect.set_options(timeout=20000)
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            record_video_dir=args.output if args.adaptive else None,
        )
        page = context.new_page()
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
        page.get_by_label("Project", exact=True).select_option(label="Field Notes")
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
        if args.all_pages and page.get_by_role("button", name="Skip", exact=True).is_visible():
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
        page.get_by_role("button", name="Replay sorting").click()
        page.get_by_role("button", name="Pause movement").click()
        expect(page.locator(".fg-sort-board")).to_have_attribute("data-paused", "true")
        depth.select_option("simple")
        expect(page.get_by_role("button", name="Earlier rule")).to_have_attribute(
            "aria-pressed", "true"
        )
        depth.select_option("technical")
        page.get_by_role("button", name="Resume movement").click()
        page.get_by_role("button", name="Returned", exact=True).click()
        expect(page.get_by_role("status").filter(has_text="left out")).to_be_visible()
        page.get_by_role(
            "checkbox", name="Try the archived note instead of the active note"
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
            page.locator(".fg-sort-slip[data-kept]").first.evaluate(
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
            page.get_by_text("Settings", exact=True).click()
        if args.adaptive:
            dispatch = next(
                item for item in repositories if item["name"] == "Dispatch Desk"
            )
            dispatch_base = f"{args.web}/api/v1/repositories/{dispatch['id']}/versions/{dispatch['latest_version']['id']}"
            project = page.request.get(f"{dispatch_base}/intelligence/project").json()
            assert project["data"]["architecture"]["components"]
            teacher = page.locator(".fg-teacher")
            teacher.locator(":scope > summary").click()
            teacher.get_by_text("Other ways to learn", exact=True).click()
            teacher.get_by_role("button", name="Show an experiment").click()
            teacher.get_by_text("Choose a different example", exact=True).click()
            catalog = teacher.get_by_label("Example", exact=True)
            for scene in (
                "request",
                "filter",
                "access",
                "storage",
                "queue",
                "compare",
                "cache",
                "recovery",
            ):
                catalog.select_option(scene)
                expect(
                    teacher.get_by_text("General teaching example.", exact=False)
                ).to_be_visible()
                exercise = teacher.locator("section")
                exercise.get_by_role("button", pressed=False).first.click()
                teacher.get_by_role("button", name="Check my understanding").click()
                teacher.get_by_role(
                    "button", name="Completes the illustrated path"
                ).focus()
                page.keyboard.press("Enter")
                expect(
                    teacher.get_by_role("status").filter(
                        has_text="Look at the middle step again"
                    )
                ).to_be_visible()
                teacher.get_by_role("button", name="Takes the alternate path").click()
                expect(
                    teacher.get_by_role("status").filter(has_text="Correct.")
                ).to_be_visible()
                teacher.get_by_role("button", name="Reset example").click()
                expect(exercise.get_by_role("button", pressed=True)).to_have_count(1)
            teacher.get_by_role("button", name="Explain with an analogy").click()
            teacher.get_by_label("Teacher explanation depth").select_option("technical")
            expect(
                teacher.get_by_text("publication boundary", exact=False)
            ).to_be_visible()
            page.screenshot(path=args.output / "teacher-mobile.png")
            teacher.locator("section").screenshot(
                path=args.output / "experiment-mobile.png"
            )
            feature = next(
                item
                for item in project["data"]["features"]
                if item["trace_target"] == "dispatch"
            )
            page.get_by_label("Project", exact=True).select_option(dispatch["id"])
            page.get_by_role("navigation", name="Project navigation").get_by_role(
                "button", name="Understand", exact=True
            ).click()
            page.get_by_role("button", name=feature["name"], exact=False).first.click()
            expect(page.locator(".fg-player")).to_be_visible()
            feature_teacher = page.locator(".fg-feature .fg-teacher")
            feature_teacher.locator(":scope > summary").click()
            expect(
                feature_teacher.get_by_text("Indexed capability", exact=False)
            ).to_be_visible()
            page.set_viewport_size({"width": 1440, "height": 900})
            page.screenshot(path=args.output / "typescript-request.png")
            for symbol in ("queueStatus", "cachedLabels", "remoteStatus"):
                candidate = next(
                    item
                    for item in project["data"]["features"]
                    if item["trace_target"] == symbol
                )
                page.get_by_role("button", name="Back to capabilities").click()
                page.get_by_role(
                    "button", name=candidate["name"], exact=False
                ).first.click()
                expect(page.locator(".fg-player")).to_be_visible()
                feature_teacher.locator(":scope > summary").click()
                feature_teacher.get_by_text("Other ways to learn", exact=True).click()
                feature_teacher.get_by_role("button", name="Show an experiment").click()
                expect(
                    feature_teacher.get_by_text(
                        "General teaching example.", exact=False
                    )
                ).to_be_visible()
                if symbol == "remoteStatus":
                    page.screenshot(
                        path=args.output / "typescript-external-boundary.png"
                    )
            denied = page.request.post(
                f"{dispatch_base}/teaching-plan",
                data={
                    "subject": "dispatch",
                    "intent": "Request flow",
                    "depth": "simple",
                    "path": "src/dispatch.ts",
                    "line": 5,
                },
            )
            assert denied.ok, denied.text()
            assert denied.json()["usage"]["requests"] == 0
            assert denied.json()["status"] == "unavailable"
            wrong_repo = page.request.post(
                f"{base}/{target}/teaching-plan",
                data={
                    "subject": "dispatch",
                    "intent": "",
                    "depth": "simple",
                    "path": "src/dispatch.ts",
                    "line": 5,
                },
            )
            assert wrong_repo.status == 404
            answer = page.request.post(
                f"{base}/{target}/development/practice?baseline={comparison['baseline_id']}",
                data={
                    "subject": lesson["subject_id"],
                    "evidence_digest": lesson["evidence_digest"],
                    "rule": "after",
                    "sample": False,
                    "predicted": True,
                },
            )
            assert answer.ok, answer.text()
            saved = answer.json()
            assert saved["version_id"] == target
            assert saved["details"]["evaluation"]["data"]["outcome"] == "correct"
            assert saved["details"]["evaluation"]["usage"]["requests"] == 0
            activity = page.request.get(f"{base}/{target}/learning").json()
            assert any(item["id"] == saved["id"] for item in activity["attempts"])
        assert not [item for item in requests if item[0] == "POST"], requests
        if args.adaptive:
            feature_teacher.get_by_role("button", name="Ask a follow-up").click()
            feature_teacher.get_by_role("textbox", name="Question").fill(
                "What happens if the remote status URL is unavailable?"
            )
            with page.expect_response(
                lambda response: response.url.endswith("/questions")
            ) as follow_up:
                feature_teacher.get_by_role("button", name="Find answer").click()
            response = follow_up.value
            assert response.ok
            assert response.json()["mode"] != "generated"
            assert dispatch["latest_version"]["id"] in response.url
        if args.project_teaching:
            page.emulate_media(reduced_motion="no-preference")
            project_picker = page.get_by_label("Project", exact=True)
            project_picker.select_option(label="Field Notes")
            nav = page.get_by_role("navigation", name="Project navigation")
            nav.get_by_role("button", name="Today", exact=True).click()
            incorrect = page.request.post(
                f"{base}/{target}/development/practice?baseline={comparison['baseline_id']}",
                data={
                    "subject": lesson["subject_id"],
                    "evidence_digest": lesson["evidence_digest"],
                    "rule": "after",
                    "sample": False,
                    "predicted": False,
                },
            )
            assert (
                incorrect.ok
                and incorrect.json()["details"]["evaluation"]["data"]["outcome"]
                == "incorrect"
            )
            page.reload(wait_until="networkidle")
            project_picker.select_option(label="Field Notes")
            nav.get_by_role("button", name="Today", exact=True).click()
            page.get_by_role("button", name="Resume guided lesson").click()
            page.get_by_role("button", name="Next step", exact=True).click()
            page.get_by_role("button", name="Finish lesson", exact=True).click()
            expect(
                page.get_by_text(
                    "This suggestion comes from your saved attempt.", exact=False
                )
            ).to_be_visible()
            page.get_by_text("Project and review notes", exact=True).click()
            page.get_by_role("button", name="Pause practice suggestions").click()
            expect(
                page.get_by_text(
                    "This suggestion comes from your saved attempt.", exact=False
                )
            ).to_have_count(0)
            page.get_by_role("button", name="Resume practice suggestions").click()
            page.get_by_role("button", name="Explore the concept", exact=True).click()
            expect(
                page.get_by_role("heading", name="Comprehensions", exact=True)
            ).to_be_visible()
            page.screenshot(path=args.output / "practice-recommendation.png")
            project_picker.select_option(label="Dispatch Desk")
            nav = page.get_by_role("navigation", name="Project navigation")
            nav.get_by_role("button", name="Understand", exact=True).click()
            overview = page.get_by_role("region", name="Learn this project")
            expect(
                overview.get_by_text("Normalizes incoming labels.", exact=False)
            ).to_be_visible()
            for depth_value in ("simple", "detailed", "technical"):
                overview.get_by_label("Journey explanation depth").select_option(
                    depth_value
                )
                expect(
                    overview.get_by_text("Normalizes incoming labels.", exact=False)
                ).to_be_visible()
            page.screenshot(path=args.output / "project-overview.png")
            overview.get_by_role("button", name="At /dispatch", exact=True).click()
            overview.get_by_role("button", name="Follow this feature").click()
            journey = page.get_by_role("region", name="Follow this feature")
            expect(
                journey.get_by_role("button", name="Clean up the label", exact=True)
            ).to_be_visible()
            journey.get_by_role("button", name="Clean up the label", exact=True).click()
            journey.get_by_label("Journey explanation depth").select_option("simple")
            expect(
                journey.get_by_text("removes extra space", exact=False)
            ).to_be_visible()
            journey.get_by_text(
                "Try the two operations on a sample", exact=True
            ).click()
            journey.get_by_role("textbox", name="Sample label").fill("  MiXeD Label  ")
            assert journey.get_by_role("textbox", name="Sample label").evaluate(
                "(el) => getComputedStyle(el).color === "
                "getComputedStyle(el.closest('.fg-journey')).color"
            )
            expect(journey.get_by_text('"mixed label"', exact=True)).to_be_visible()
            journey.get_by_label("Journey explanation depth").select_option("detailed")
            expect(
                journey.get_by_text("retains interior whitespace", exact=False)
            ).to_be_visible()
            journey.get_by_label("Journey explanation depth").select_option("technical")
            expect(
                journey.get_by_text("dispatch → normalize", exact=False)
            ).to_be_visible()
            expect(journey.get_by_role("textbox", name="Sample label")).to_have_value(
                "  MiXeD Label  "
            )
            journey.screenshot(path=args.output / "cross-file-journey.png")
            journey.get_by_role("button", name="Open this source").click()
            expect(
                page.locator("#advanced").get_by_text(
                    "return input.trim().toLowerCase()", exact=False
                )
            ).to_be_visible()
            page.screenshot(path=args.output / "cross-file-source.png")
            page.get_by_role("button", name="Back to capabilities").click()
            page.get_by_role(
                "button", name="HTTP operations under /remote", exact=True
            ).click()
            for width in (1440, 390, 320):
                page.set_viewport_size({"width": width, "height": 900})
                label = page.locator(".fg-trace-nodes strong").first
                assert (
                    label.evaluate(
                        "(el) => el.clientHeight / parseFloat(getComputedStyle(el).lineHeight)"
                    )
                    < 4
                )
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
                page.screenshot(path=args.output / f"external-{width}.png")
            project_picker.select_option(label="Workshop Ledger")
            nav.get_by_role("button", name="Understand", exact=True).click()
            expect(
                overview.get_by_text("adds supplied material quantities", exact=False)
            ).to_be_visible()
            page.get_by_role("button", name="count_materials", exact=False).last.click()
            journey.get_by_label("Journey explanation depth").select_option("simple")
            expect(
                journey.get_by_text("Put 3 items and 4 items together", exact=False)
            ).to_be_visible()
            journey.get_by_text("Try adding two piles", exact=True).click()
            journey.get_by_label("Items in the second pile").select_option("0")
            expect(journey.get_by_text("3 items", exact=True)).to_have_count(2)
            page.emulate_media(reduced_motion="reduce")
            assert (
                journey.locator(".fg-journey-description").evaluate(
                    "(el) => getComputedStyle(el).animationName"
                )
                == "none"
            )
            journey.screenshot(path=args.output / "ledger-320.png")
        assert not errors, errors
        print(
            "Indexed lesson, prediction, source, focus, resume and motion passed. "
            "Deterministic browser interactions issued zero POST requests."
        )
        context.close()
        if page.video:
            page.video.save_as(args.output / "motion.webm")
            page.video.delete()
        browser.close()


if __name__ == "__main__":
    main()
