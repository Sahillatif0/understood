"""Mock the indexed-source API and test the real inspector; no model calls."""

import argparse
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from v45_workspace_citation_browser import BASE, CODE, FILE, VERS


def verify(browser, url, width, height):
    repo = {
        "id": "fixture-repository",
        "name": "Links",
        "source_kind": "local",
        "source_key": "fixture",
        "allow_remote_source": False,
        "latest_version": VERS,
    }
    entry = {"id": "links", "label": "LinkRow", "path": FILE["path"], "line": 28}
    entries = {k: [] for k in ("screen", "api", "worker", "command")}
    entries["function"] = [entry]
    lesson = {
        "name": "LinkRow",
        "line": 27,
        "purpose": "Display a link",
        "parameters": ["item"],
        "form_fields": [],
        "steps": [
            {
                "column": 1,
                "line": 27,
                "label": "Read item",
                "excerpt": "function LinkRow({item}) {",
            },
            {"column": 2, "line": 28, "label": "Check the address", "excerpt": CODE},
        ],
        "partial": False,
    }
    fixtures = {
        "/api/v1/experience/settings": {"source_sharing": False},
        "/api/v1/repositories": [repo],
        "/api/v1/repositories/fixture-repository/versions": [VERS],
        BASE + "/development": {"groups": [], "state": "first_use", "limitations": []},
        BASE + "/learning": {"states": {}, "reviews": [], "attempts": [], "recent": []},
        BASE + "/intelligence/capability-map": {
            "entries": entries,
            "coverage_partial": False,
        },
        BASE + "/intelligence/areas": {"areas": [], "truncated": False},
        BASE + "/concepts": {"concepts": []},
        BASE + "/function-lesson": {"lesson": lesson},
        BASE + "/file-at": FILE,
    }
    errors = []
    pending = []
    mode = "loading"

    def replay(route):
        req = route.request
        if not req.url.startswith(url + "/"):
            return route.abort()
        parsed = urlsplit(req.url)
        path = parsed.path
        if not path.startswith("/api/"):
            return route.continue_()
        if path == BASE + "/file-at":
            if mode == "loading":
                pending.append(route)
                return
            if mode == "missing":
                return route.fulfill(status=404, json={"message": "Not found"})
        if path == BASE + "/files/" + FILE["id"]:
            if mode == "failed":
                return route.fulfill(status=503, json={"message": "Unavailable"})
            query = parse_qs(parsed.query)
            assert "lines" in query and "end" not in query, query
            start = int(query["start"][0])
            end = min(350, start + int(query["lines"][0]) - 1)
            rows = {28: CODE, 30: "// " + "x" * 180}
            text = "\n".join(rows.get(i, f"// Row {i}") for i in range(start, end + 1))
            return route.fulfill(
                json=dict(
                    FILE, text=text, start_line=start, end_line=end, total_lines=350
                )
            )
        if path in fixtures and req.method == "GET":
            return route.fulfill(json=fixtures[path])
        return route.fulfill(status=404, json={"message": "No fixture"})

    page = browser.new_page(
        viewport={"width": width, "height": height},
        has_touch=width < 700,
        is_mobile=width < 700,
        service_workers="block",
    )
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("**/*", replay)
    page.goto(url + "/?tab=Today", wait_until="domcontentloaded", timeout=90000)
    trigger = page.get_by_role("button", name="View source", exact=True)
    trigger.click(timeout=20000)
    drawer = page.get_by_role(
        "dialog", name=f"Source code inspector for {FILE['path']}"
    )
    close = drawer.get_by_role("button", name="Close source inspector")
    panel = drawer.get_by_role("region", name="Source and walkthrough")
    pages = drawer.get_by_role("navigation", name="Source pages")
    cited = panel.locator('[aria-current="location"]')
    loading = drawer.get_by_text("Loading indexed source…")
    expect(close).to_be_focused()
    expect(loading).to_be_visible()
    mode = "ready"
    pending.pop().fulfill(json=FILE)
    expect(cited).to_contain_text(CODE)
    expect(cited).to_be_in_viewport()
    expect(loading).to_have_count(0)
    # Both directions must stay in the drawer even at the tab order boundaries.
    first = drawer.get_by_role("button", name="Open in workspace")
    last = pages.get_by_role("button", name="Next")
    first.press("Shift+Tab")
    expect(last).to_be_focused()
    last.press("Tab")
    expect(first).to_be_focused()

    expect(pages).to_contain_text("Lines 18–167 of 350")
    for action, lines in (
        ("Next", "168–317"),
        ("Next", "318–350"),
        ("Previous", "168–317"),
        ("Previous", "18–167"),
        ("Previous", "1–17"),
        ("Next", "18–167"),
        ("Next", "168–317"),
        ("Line 28", "18–167"),
    ):
        pages.get_by_role("button", name=action, exact=True).click()
        expect(pages).to_contain_text(f"Lines {lines} of 350")
    expect(cited).to_be_in_viewport()
    drawer.get_by_text("Walk through this function").click()
    walk = drawer.get_by_role("region", name="Walkthrough: LinkRow")
    walk.get_by_role("button", name="Next", exact=True).click()
    expect(walk.get_by_text("Source step 2 of 2")).to_be_visible()
    walk.get_by_text("Inspect conditional branches and source notes").click()
    assert drawer.evaluate(
        "d => d.scrollHeight <= d.clientHeight && d.clientHeight <= innerHeight"
    )
    assert panel.evaluate(
        "p => p.scrollHeight > p.clientHeight && p.scrollWidth <= p.clientWidth"
    )
    # Start at the expanded walkthrough, scroll down to the final row and back.
    panel.focus()
    page.keyboard.press("End")
    page.wait_for_function(
        "p => p.scrollTop + p.clientHeight >= p.scrollHeight - 1",
        arg=panel.element_handle(),
        timeout=5000,
    )
    expect(panel.get_by_text("// Row 167", exact=True)).to_be_in_viewport()
    expect(close).to_be_in_viewport()
    panel.press("Home")
    expect(drawer.get_by_text("Walk through this function")).to_be_in_viewport()
    page.keyboard.press("Escape")
    expect(drawer).to_have_count(0)
    expect(trigger).to_be_focused()

    for mode in ("missing", "failed"):
        page.reload(wait_until="domcontentloaded")
        trigger.click()
        expect(drawer.get_by_role("alert")).to_contain_text(
            "not found" if mode == "missing" else "Could not load"
        )
        expect(loading).to_have_count(0)
        if mode == "failed":
            mode = "ready"
            drawer.get_by_role("button", name="Retry").click()
            expect(cited).to_be_in_viewport()
        close.click()
        expect(trigger).to_be_focused()
    assert not errors, errors
    page.context.close()
    print(f"Source inspector passed at {width}×{height}.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=args.chromium)
        for size in ((320, 640), (390, 844), (1280, 900)):
            verify(chromium, f"http://127.0.0.1:{args.port}", *size)
        chromium.close()
