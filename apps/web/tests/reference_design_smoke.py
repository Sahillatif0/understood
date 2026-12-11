"""Capture the reference flows against already indexed local projects; no model calls."""
import json
import os
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

WEB = os.environ.get("UNDERSTOOD_WEB", "http://127.0.0.1:3005")
API = os.environ.get("UNDERSTOOD_API", "http://127.0.0.1:8001")
OUT = Path(__file__).resolve().parents[3] / "test-results" / "design-redesign"
OUT.mkdir(parents=True, exist_ok=True)
with urlopen(f"{API}/api/v1/repositories?limit=200", timeout=20) as response:
    repositories = json.load(response)


def repository(source_key):
    match = next((repo for repo in repositories if repo["source_key"] == source_key and repo.get("latest_version")), None)
    if not match:
        raise RuntimeError(f"Index {source_key} before running this check")
    return match["id"]


HAQDAAR = repository("github:saim-x/haqdaar")
CONDUIT = repository("github:gothinkster/react-redux-realworld-example-app")
HUMANIZE = repository("github:python-humanize/humanize")
FLASK = repository("github:pallets/flask")
LIBRARY = repository("github:pallets/itsdangerous")


def select(page, identifier):
    page.goto(WEB, wait_until="networkidle", timeout=60000)
    page.get_by_label("Project", exact=True).select_option(identifier)


def capture(page, name, width):
    assert not page.evaluate("document.documentElement.scrollWidth > innerWidth"), (
        f"{name} overflows at {width}px"
    )
    page.screenshot(path=str(OUT / f"{name}-{width}.png"))


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True)
    for width, height in [(1586, 992), (1280, 800), (390, 844)]:
        motion = "no-preference" if width == 1586 else "reduce"
        page = browser.new_page(viewport={"width": width, "height": height}, reduced_motion=motion)
        inference = []
        page.on("request", lambda request: inference.append(request.url) if request.method == "POST" and ("/questions" in request.url or "/embeddings" in request.url) else None)

        select(page, CONDUIT)
        if width == 390:
            menu = page.get_by_role("button", name="Menu", exact=True)
            menu.press("Enter")
            assert page.get_by_label("Project navigation").is_visible()
            menu.press("Enter")
        page.get_by_role("button", name="Signed in", exact=True).click()
        assert page.get_by_role("button", name="Sign in", exact=True).count() == 0
        page.get_by_role("button", name="New Post", exact=True).click()
        preview = page.get_by_label("Selected feature preview")
        preview.get_by_text("Publish Article", exact=False).first.wait_for()
        page.keyboard.press("Tab")
        assert page.evaluate("getComputedStyle(document.activeElement).outlineStyle !== 'none'"), "Keyboard focus is not visible"
        page.evaluate("window.scrollTo(0,0)")
        capture(page, "atlas", width)
        preview.get_by_role("button", name="View source", exact=True).click()
        source_panel = page.locator("#advanced")
        source_panel.get_by_role("heading", name="src/components/Editor.js", exact=True).wait_for(timeout=30000)
        source_panel.get_by_label("Source code, starting at line 33").locator("pre").filter(has_text="class Editor extends React.Component").wait_for()

        select(page, HAQDAAR)
        page.get_by_role("button", name="Apply Wizard", exact=True).click()
        page.get_by_role("button", name="Start walkthrough").click()
        path = page.get_by_label("Feature learning path")
        path.locator(".journey-node").nth(1).click()
        page.get_by_role("button", name="Detailed", exact=True).last.click()
        assert path.locator('.journey-node[aria-current="step"]').inner_text().startswith("Action")
        page.get_by_role("button", name="Simple", exact=True).last.click()
        journey = page.locator(".journey-practice").get_by_label("Illustrated learning path")
        journey.wait_for(timeout=30000)
        journey.get_by_role("button", name="Retake a photo").click()
        assert page.locator(".journey-practice").get_by_text("See how a document flagged for retake affects this check.").is_visible()
        page.get_by_role("button", name="Technical", exact=True).last.click()
        waypoint = page.locator(".waypoint-reading")
        assert "photo" in waypoint.locator("h3").inner_text().lower()
        evidence = waypoint.get_by_label("Selected step source")
        if width <= 700:
            evidence.get_by_text("Show indexed source").click()
        highlighted = evidence.locator("code[data-active=true]")
        highlighted.wait_for()
        assert highlighted.inner_text().split()[0] == waypoint.locator(".fg-source-link").first.inner_text().rsplit(":",1)[1]
        page.get_by_role("button", name="Simple", exact=True).last.click()
        assert page.locator(".journey-practice").get_by_text("See how a document flagged for retake affects this check.").is_visible(), "Switching depth lost the selected waypoint"
        journey.get_by_role("button", name="Revisit document inputs").click()
        assert page.locator(".journey-practice").get_by_role("heading", name="Add documents").is_visible()
        page.locator(".journey-practice .visual-journey").evaluate("element => element.scrollIntoView({block: 'start'})")
        capture(page, "journey", width)
        page.locator(".journey-practice").get_by_role("button", name="Try this step", exact=True).click()
        prediction = page.locator(".journey-practice .lesson-first__prediction")
        prediction.get_by_label("Submission stops for a retake").check()
        prediction.get_by_role("button", name="Check what happens", exact=True).click()
        comparison = prediction.get_by_label("Compare outcomes")
        comparison.evaluate("element => element.scrollIntoView({block: 'start'})")
        capture(page, "comparison", width)
        slider = comparison.get_by_label("Compare the samples")
        slider.focus()
        page.keyboard.press("Home")
        before = comparison.inner_text()
        page.keyboard.press("End")
        assert comparison.inner_text() != before, "Comparison keyboard control did not change feedback"
        slider.click(position={"x": 15, "y": 15})
        assert int(slider.input_value()) < 50

        select(page, HUMANIZE)
        page.get_by_role("button", name="Show all 19 entries").click()
        page.get_by_role("button", name="naturalsize", exact=True).click()
        page.get_by_role("button", name="Start walkthrough").click()
        page.get_by_text("Walk through this function").click()
        lab = page.get_by_label("Binary size prediction")
        lab.wait_for(timeout=30000)
        assert lab.locator(".byte-lab__feedback").count() == 0
        lab.evaluate("element => element.scrollIntoView({block: 'start'})")
        capture(page, "prediction", width)
        lab.get_by_label("1.0 KiB").check()
        lab.get_by_role("button", name="Check prediction").click()
        assert "right" in lab.locator("[role=status]").inner_text().lower()
        lab.get_by_label("Set bytes on ruler").focus()
        page.keyboard.press("Home")
        assert lab.get_by_label("Amount in bytes").input_value() == "0"
        ruler = lab.get_by_label("Set bytes on ruler")
        bounds = ruler.bounding_box()
        y = bounds["y"] + bounds["height"] / 2
        page.mouse.move(bounds["x"] + 14, y)
        page.mouse.down()
        page.mouse.move(bounds["x"] + bounds["width"] * 0.75, y, steps=8)
        page.mouse.up()
        assert int(ruler.input_value()) > 1024, "Dragging the ruler did not change the amount"

        select(page, FLASK)
        page.get_by_text("Find the feature you came for").click()
        page.get_by_label("Feature, action, or function name").fill("request.form title body")
        page.get_by_role("button", name="Find in code").click()
        hit = page.locator("article").filter(has_text="examples/tutorial/flaskr/blog.py:60").last
        hit.get_by_text("Walk through this function").click()
        trace = hit.get_by_label("Follow the implementation")
        trace.wait_for(timeout=30000)
        source = trace.get_by_label("Selected step source")
        if width <= 700:
            source.get_by_text("Show indexed source").click()
        source.locator("code[data-active=true]").wait_for()
        first = source.locator("code[data-active=true]").inner_text()
        trace.get_by_role("button", name="Next", exact=True).click()
        source.locator("code[data-active=true]").filter(has_text="request.form").wait_for()
        assert source.locator("code[data-active=true]").inner_text() != first
        for level in ["Simple","Detailed","Technical"]:
            trace.get_by_role("button", name=level, exact=True).click()
        source.locator("code[data-active=true]").filter(has_text="request.form").wait_for()
        source.get_by_role("button", name="Open exact source").click()
        page.get_by_label("Source code, starting at line 65").wait_for(timeout=30000)
        trace.evaluate("element => element.scrollIntoView({block: 'start'})")
        capture(page, "technical", width)
        trace.get_by_role("button", name="Database insert", exact=False).click()
        source.locator('code[data-active=true]').filter(has_text="db.execute").wait_for()
        assert "INSERT INTO post" in source.inner_text()
        assert not page.evaluate("document.documentElement.scrollWidth > innerWidth"), f"Overflow at {width}px"
        select(page, LIBRARY)
        page.get_by_text("Not all are public APIs.", exact=False).wait_for()
        assert page.get_by_label("Filter by role labels found in source").count() == 0, "A library should not require human-role filters"
        assert not inference, f"Unexpected inference request: {inference}"
        print(f"{width}px: five views, keyboard controls, source synchronization and no inference requests")
        page.close()
    browser.close()
