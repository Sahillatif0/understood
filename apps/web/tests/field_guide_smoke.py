"""Exercise the production Field Guide with indexed data and inference blocked."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--web", default="http://127.0.0.1:13005")
parser.add_argument("--api", required=True)
parser.add_argument("--output", type=Path, default=Path("test-results/field-guide"))
parser.add_argument("--record", action="store_true")
parser.add_argument("--saved-lesson", type=Path)
parser.add_argument("--saved-revision")
args = parser.parse_args()
if bool(args.saved_lesson) != bool(args.saved_revision):
    parser.error("--saved-lesson and --saved-revision must be provided together")
args.output.mkdir(parents=True, exist_ok=True)
saved_lesson = (
    json.loads(args.saved_lesson.read_text(encoding="utf-8-sig"))
    if args.saved_lesson
    else None
)
expect.set_options(timeout=25_000)

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    video = (
        {
            "record_video_dir": args.output,
            "record_video_size": {"width": 1440, "height": 900},
        }
        if args.record
        else {}
    )
    context = browser.new_context(viewport={"width": 1672, "height": 941}, **video)
    context.tracing.start(screenshots=True, snapshots=True, sources=False)
    page = context.new_page()
    errors = []
    unsupported_requests = []
    no_repositories = False
    generation_state = None
    replay_lesson = False
    page.on("pageerror", lambda exc: errors.append(str(exc)))

    def proxy(route):
        request = route.request
        url = urlsplit(request.url)
        if no_repositories and url.path == "/api/v1/repositories":
            return route.fulfill(json=[])
        if request.method != "GET":
            payload = request.post_data_json
            if request.method == "POST" and (
                url.path.endswith("/activity")
                or (url.path.endswith("/reflections") and not payload.get("evaluate"))
            ):
                pass
            else:
                unsupported_requests.append(str(url.path))
                return route.abort()
        destination = args.api + url.path + (f"?{url.query}" if url.query else "")
        response = route.fetch(url=destination, timeout=35_000)
        if generation_state and url.path.endswith("/development") and response.ok:
            payload = response.json()
            payload["generation"]["status"] = generation_state
            return route.fulfill(json=payload)
        if (
            replay_lesson
            and saved_lesson
            and url.path.endswith("/learning/comprehensions")
        ):
            payload = response.json()
            base = url.path.rsplit("/learning", 1)[0]
            versions = context.request.get(args.api + base.rsplit("/", 1)[0]).json()
            version = next(item for item in versions if base.endswith("/" + item["id"]))
            assert version["commit_sha"] == args.saved_revision
            assert payload["concept"]["id"] == saved_lesson["concept"]["id"]
            evidence = []
            for item in saved_lesson["evidence"]:
                file = context.request.get(
                    f"{args.api}{base}/file-at?{urlencode({'path': item['path']})}"
                ).json()
                source = context.request.get(
                    f"{args.api}{base}/files/{file['id']}?start={item['start_line']}"
                ).json()
                lines = item["end_line"] - item["start_line"] + 1
                assert source["start_line"] == item["start_line"]
                retained = "\n".join(source["text"].splitlines()[:lines])
                assert retained.rstrip("\n") == item["content"].rstrip("\n")
                evidence.append({**item, "version_id": version["id"]})
            payload["generation"] = saved_lesson["generation"]
            payload["evidence"] = evidence
            return route.fulfill(json=payload)
        return route.fulfill(response=response)

    page.route("**/api/v1/**", proxy)

    def page_tab(name):
        page.get_by_role("button", name=name, exact=True).click()
        expect(page.get_by_role("button", name=name, exact=True)).to_have_attribute(
            "aria-current", "page"
        )

    def screenshot(name):
        page.evaluate("window.scrollTo(0, 0)")
        page.evaluate("document.fonts.ready")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
        page.screenshot(path=args.output / f"{name}.png", animations="disabled")

    def choose_import():
        picker = page.get_by_label("Explore a capability")
        expect(picker).to_be_visible()
        options = picker.locator("option").all_text_contents()
        option = next(
            (label for label in options if label.endswith("/repositories")), options[1]
        )
        picker.select_option(label=option)
        expect(page.get_by_role("slider", name="Execution step")).to_be_visible()

    page.goto(args.web, wait_until="domcontentloaded", timeout=90_000)
    expect(
        page.get_by_role("heading", name="Your engineering briefing")
    ).to_be_visible()
    expect(page.locator(".fg-today-feature")).to_be_visible()
    page.get_by_role("button", name="Read the change", exact=False).click()
    expect(page.locator(".fg-change-layout")).to_be_visible()
    expect(
        page.get_by_text("AI explanations are unavailable", exact=False)
    ).to_be_visible()
    screenshot("master-aspect-changes")
    page.set_viewport_size({"width": 1586, "height": 992})
    base = page.get_by_label("Compare against", exact=True)
    target = page.get_by_label("Target snapshot", exact=True)
    target_id = target.input_value()
    base.select_option(target_id)
    expect(
        page.get_by_text("There are no behavior changes", exact=False)
    ).to_be_visible()
    base.select_option("")
    expect(page.locator(".fg-change-layout")).to_be_visible()
    page.locator(".fg-full-diff summary").first.click()
    expect(page.locator(".fg-full-diff[open] pre").first).to_be_visible()
    page.locator(".fg-code-note[data-side=before] button").first.click()
    expect(page.get_by_text("Earlier source", exact=False)).to_be_visible()
    page.get_by_role("button", name="Close source").click()
    page.keyboard.press("Control+k")
    expect(page.get_by_role("dialog", name="Workspace commands")).to_be_visible()
    page.get_by_role("textbox", name="Find a page or action").fill("Understand")
    page.keyboard.press("Enter")
    choose_import()
    screenshot("master-aspect-understand")
    slider = page.get_by_role("slider", name="Execution step")
    source_before = page.locator(".fg-inspector-code").inner_text()
    page.get_by_role("button", name="Next step").click()
    assert page.locator(".fg-inspector-code").inner_text() != source_before
    page.get_by_role("button", name="Technical", exact=True).click()
    expect(page.get_by_role("button", name="Technical", exact=True)).to_have_attribute(
        "aria-pressed", "true"
    )
    page.get_by_role("button", name="Close source inspector").click()
    expect(page.locator(".fg-source-inspector")).to_be_hidden()
    page.get_by_role("button", name="Open source inspector").click()
    slider.press("End")
    expect(page.get_by_role("button", name="Next step")).to_be_disabled()
    page.get_by_role("button", name="Play", exact=False).click()
    expect(page.get_by_role("button", name="Pause", exact=False)).to_be_visible()
    if args.record:
        expect(page.locator(".fg-trace-marker")).to_be_visible()
        page.wait_for_timeout(900)
    page.get_by_role("button", name="Pause", exact=False).click()
    page.get_by_role("button", name="Open revision", exact=False).click()
    expect(page.locator("#advanced")).to_have_attribute("open", "")
    page_tab("Knowledge")
    page.get_by_role("button", name="Comprehensions", exact=True).first.click()
    expect(
        page.get_by_role("heading", name="Comprehensions", exact=True)
    ).to_be_visible()
    page.get_by_role("checkbox", name="app.js").check()
    expect(page.locator(".fg-filter-output")).to_contain_text("app.js")
    page.get_by_role("button", name="Both paths").click()
    expect(page.get_by_text("Both paths are keys")).to_be_visible()
    page.get_by_label("Your explanation").fill(
        "The exact indexed paths pass the check."
    )
    with page.expect_response(
        lambda response: response.url.endswith("/reflections")
    ) as saved:
        page.get_by_role("button", name="Save reflection", exact=True).click()
    assert saved.value.ok
    assert saved.value.json()["details"]["evaluation"]["status"] == "saved"
    screenshot("master-aspect-knowledge")
    page_tab("Today")
    screenshot("master-aspect-today")
    for width, height in ((1440, 900), (1280, 800), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        for name in ("Today", "Changes", "Understand", "Knowledge"):
            page_tab(name)
            if name == "Understand":
                expect(page.locator(".fg-trace-layout")).to_be_visible()
            elif name == "Knowledge":
                expect(page.locator(".fg-lesson")).to_be_visible()
            elif name == "Changes":
                expect(page.locator(".fg-change-layout")).to_be_visible()
            else:
                expect(page.locator(".fg-today-feature")).to_be_visible()
            screenshot(f"{name.lower()}-{width}")
    if saved_lesson:
        page.set_viewport_size({"width": 1440, "height": 900})
        replay_lesson = True
        page.reload()
        page_tab("Knowledge")
        page.get_by_role("button", name="Comprehensions", exact=True).first.click()
        expect(page.get_by_text("The concept in depth", exact=True)).to_be_visible()
        screenshot("knowledge-saved-1440")
        replay_lesson = False
        page.reload()
        page.set_viewport_size({"width": 390, "height": 844})
    page.emulate_media(reduced_motion="reduce")
    page_tab("Understand")
    if saved_lesson:
        choose_import()
    assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
    expect(
        page.locator(".fg-player").get_by_role("button", name="Play", exact=False)
    ).to_have_count(0)
    expect(page.get_by_role("slider", name="Execution step")).to_be_visible()
    page.get_by_role("button", name="Use dark forest theme").click()
    expect(page.locator(".field-guide")).to_have_attribute("data-theme", "dark")
    screenshot("dark-mobile")
    for generation_state, message in (
        ("partial", "Partial explanation"),
        ("failed", "Explanation generation failed"),
    ):
        page.reload()
        page_tab("Changes")
        expect(page.get_by_text(message, exact=False)).to_be_visible()
        expect(page.locator(".fg-change-layout")).to_be_visible()
        screenshot(f"generation-{generation_state}")
    generation_state = None
    no_repositories = True
    page.reload()
    expect(page.get_by_label("GitHub URL")).to_be_visible()
    screenshot("onboarding-mobile")
    context.tracing.stop(path=args.output / "interaction-trace.zip")
    assert not unsupported_requests, json.dumps(unsupported_requests)
    assert not errors, errors
    context.close()
    if page.video:
        page.video.save_as(args.output / "field-guide-motion.webm")
        page.video.delete()
    browser.close()
print("Production Field Guide browser checks passed with model requests blocked.")
