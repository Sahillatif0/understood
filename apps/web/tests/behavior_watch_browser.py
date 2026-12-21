"""Exercise the watched-behavior UI on deterministic snapshot responses."""

import argparse
import re
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from v45_workspace_citation_browser import BASE, PROJECT, VERS

NEW = {**VERS, "id": "newer", "commit_sha": "b" * 40, "published_at": "2026-01-02T00:00:00Z"}
NEW_BASE = BASE.rsplit("/", 1)[0] + "/newer"
PATH = "src/component/Timetable.js"
FILE = {"id": "timetable", "language": "javascript", "path": PATH}
OLD_MATCH = "return savedClasses.some((each) => val.includes(String(each.val).toLowerCase()));"
NEW_MATCH = "return cleanVal === cleanEach;"
SEARCH = "if (onlyMyClasses) return val.includes(query);"


def excerpt(line, text):
    return {"start_line": line, "end_line": line, "text": text}


def verify(url, chromium, width):
    latest = VERS
    asks = []
    comparisons = []
    errors = []

    def replay(route):
        req = route.request
        if not req.url.startswith(url + "/"):
            return route.abort()
        parsed = urlsplit(req.url)
        path = parsed.path
        root = BASE.rsplit("/versions/", 1)[0]
        repo = {
            "id": "fixture-repository", "name": "Timetable", "source_kind": "github",
            "source_key": "fixture", "latest_version": latest, "allow_remote_source": False,
        }
        if path == "/api/v1/repositories":
            return route.fulfill(json=[repo])
        if path == root:
            return route.fulfill(json=repo)
        if path == root + "/versions":
            return route.fulfill(json=[VERS] if latest == VERS else [NEW, VERS])
        if path == "/api/v1/experience/settings":
            return route.fulfill(json={"source_sharing": False})
        if path == BASE + "/questions" and req.method == "POST":
            asks.append(req.post_data_json)
            return route.fulfill(json={
                "answer": "Saved classes match by substring.",
                "citations": [{"id": "matching", "path": PATH, **excerpt(77, OLD_MATCH)}],
            })
        if path == NEW_BASE + "/compare-behavior-evidence" and req.method == "POST":
            payload = req.post_data_json
            comparisons.append(payload)
            assert payload["baseline_version_id"] == VERS["id"]
            assert payload["path"] == PATH
            if payload["start_line"] == 77:
                return route.fulfill(json={
                    "state": "excerpt_changed", "baseline": excerpt(77, OLD_MATCH),
                    "target": None, "target_context": excerpt(80, NEW_MATCH),
                })
            assert payload["start_line"] == 79
            return route.fulfill(json={
                "state": "excerpt_unchanged", "baseline": excerpt(79, SEARCH),
                "target": excerpt(83, SEARCH), "target_context": None,
                "changed_dependencies": ["src/helpers.js"] if len(comparisons) > 2 else [],
                "dependencies_truncated": False,
            })
        for base in (NEW_BASE, BASE):
            if path == base + "/file-at":
                assert parse_qs(parsed.query)["path"] == [PATH]
                return route.fulfill(json=FILE)
            if path == base + "/files/timetable":
                line = int(parse_qs(parsed.query)["start"][0])
                source = {(BASE, 77): OLD_MATCH, (BASE, 79): SEARCH, (NEW_BASE, 80): NEW_MATCH}
                if (base, line) in source:
                    return route.fulfill(json={**FILE, **excerpt(line, source[base, line]), "total_lines": 100})
            if path == base + "/intelligence/project":
                return route.fulfill(json=PROJECT)
            if path == base + "/development":
                return route.fulfill(json={"groups": [], "state": "first_use", "limitations": []})
        if path.startswith("/api/"):
            return route.fulfill(status=404, json={"message": "No fixture"})
        route.continue_()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chromium)
        page = browser.new_page(viewport={"width": width, "height": 844}, accept_downloads=True)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", replay)
        page.goto(url + "/?atlas=ask", wait_until="domcontentloaded")
        page.get_by_role("tab", name="Ask & Saved Lessons").click(timeout=30000)
        qa = page.get_by_role("region", name="Ask the codebase and saved lessons")
        qa.get_by_role("textbox").fill("How do saved classes match?")
        qa.get_by_role("textbox").press("Enter")
        qa.get_by_role("button", name="Track rule").click()
        panel = page.get_by_role("region", name="Tracked Rules")
        expect(panel).to_be_visible()
        expect(page).to_have_url(re.compile(r"[?&]tab=Watch(?:&|$)"))
        assert panel.evaluate("el => el.contains(document.activeElement)")

        def edit_behavior(form, expected, example):
            form.get_by_role("textbox", name="Expected behavior", exact=True).fill(expected)
            form.get_by_label("Example input and expected outcome").fill(example)

        expect(panel.get_by_label("Source path")).to_have_value(PATH)
        expect(panel.get_by_label("Start line")).to_have_value("77")
        edit_behavior(panel, "Saved classes match by substring", "BCS-7 matches BCS-7A.")
        panel.get_by_role("button", name="Preview evidence").click()
        expect(panel.get_by_text(OLD_MATCH, exact=True)).to_be_visible()
        save = panel.get_by_role("button", name="Save rule")
        expect(save).to_be_disabled()
        panel.get_by_role("checkbox").check()
        save.click()
        panel.get_by_role("button", name="New rule").click()
        edit_behavior(panel, "Free-text search matches a substring", "BCS-7 finds BCS-7A.")
        panel.get_by_label("Source path").fill(PATH)
        panel.get_by_label("Start line").fill("79")
        panel.get_by_label("End line").fill("79")
        panel.get_by_role("button", name="Preview evidence").click()
        panel.get_by_role("checkbox").check()
        save.click()
        expect(panel.get_by_role("article")).to_have_count(2)
        expect(panel.get_by_text("Re-index this repository", exact=False)).to_have_count(2)

        latest = NEW
        page.reload(wait_until="domcontentloaded")
        expect(panel).to_be_visible()
        saved = panel.get_by_role("article").filter(has_text="Saved classes match by substring")
        search = panel.get_by_role("article").filter(has_text="Free-text search matches a substring")
        saved.get_by_role("button", name="Compare evidence").click()
        search.get_by_role("button", name="Compare evidence").click()
        expect(saved.get_by_text("Needs review", exact=True)).to_be_visible()
        saved.get_by_text("Show comparison evidence").click()
        expect(saved.get_by_text("Nearby lines only · not a match", exact=False)).to_be_visible()
        expect(search.get_by_text("Evidence unchanged · reanchored", exact=True)).to_be_visible()
        search.get_by_text("Show matched evidence").click()
        expect(search.get_by_text("Matched excerpt · Lines 83–83", exact=True)).to_be_visible()
        saved.get_by_role("button", name="Review newer snapshot").click()
        saved.get_by_label("Review outcome").select_option("changed")
        edit_behavior(saved, "Saved classes require normalized equality", "BCS-7 does not match BCS-7A.")
        saved.get_by_label("Start line").fill("80")
        saved.get_by_label("End line").fill("80")
        saved.get_by_role("button", name="Preview evidence").click()
        saved.get_by_role("checkbox").check()
        saved.get_by_role("button", name="Save reviewed revision").click()

        final = panel.get_by_role("article").filter(has_text="Saved classes require normalized equality")
        expect(final.get_by_text("Behavior change confirmed", exact=False).first).to_be_visible()
        final.get_by_text("Approved source and history (2)").click()
        expect(final.get_by_text(OLD_MATCH, exact=True)).to_be_visible()
        with page.expect_download() as event:
            final.get_by_role("button", name="Export Markdown").click()
        with open(event.value.path(), encoding="utf-8") as export:
            content = export.read()
        assert VERS["commit_sha"] in content and NEW["commit_sha"] in content
        assert OLD_MATCH in content and NEW_MATCH in content
        search.get_by_role("button", name="Compare evidence").click()
        expect(search.get_by_text("Needs review", exact=True)).to_be_visible()
        expect(search.get_by_text("src/helpers.js", exact=True)).to_be_visible()
        assert len(asks) == 1 and len(comparisons) == 3
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert not errors, errors
        browser.close()
        print(f"Watched behaviors: {width}px passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:3000")
    parser.add_argument("--chromium")
    args = parser.parse_args()
    for width in (390, 1280):
        verify(args.url, args.chromium, width)
