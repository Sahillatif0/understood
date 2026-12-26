"""Exercise project routing, keyboard navigation and focus without a backend or model."""

import argparse
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from v45_workspace_citation_browser import BASE, FILE, PROJECT, VERS


def verify(url, chromium, width):
    errors = []
    writes = []
    repo = {
        "id": "fixture-repository",
        "name": "Fixture",
        "source_kind": "local",
        "source_key": "fixture",
        "allow_remote_source": False,
        "latest_version": VERS,
    }
    fixtures = {
        "/api/v1/experience/settings": {"source_sharing": False},
        "/api/v1/repositories": [repo],
        "/api/v1/repositories/fixture-repository/versions": [VERS],
        BASE + "/development": {
            "groups": [],
            "state": "first_use",
            "limitations": [],
            "stale_walkthroughs": [],
            "target_id": VERS["id"],
            "baseline_id": None,
        },
        BASE + "/learning": {"states": {}, "reviews": [], "attempts": [], "recent": []},
        BASE + "/intelligence/capability-map": {
            "entries": {key: [] for key in ("screen", "api", "worker", "command", "function")},
        },
        BASE + "/intelligence/areas": {"areas": [], "truncated": False},
        BASE + "/intelligence/project": PROJECT,
        BASE + "/concepts": {"concepts": []},
        BASE + "/files": [FILE],
    }

    def replay(route):
        req = route.request
        if not req.url.startswith(url + "/"):
            return route.abort()
        path = urlsplit(req.url).path
        if path.startswith("/api/"):
            if req.method != "GET":
                writes.append(path)
            elif path in fixtures:
                return route.fulfill(json=fixtures[path])
            return route.fulfill(status=404, json={"message": "No fixture"})
        route.continue_()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chromium)
        page = browser.new_page(viewport={"width": width, "height": 844})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", replay)

        def navigate(name):
            if width < 801:
                page.get_by_role("button", name="Menu", exact=True).click()
            nav = page.get_by_role("navigation", name="Project navigation")
            nav.get_by_role("button", name=name, exact=True).click()

        def command(name):
            page.keyboard.press("Control+k")
            query = page.get_by_role("textbox", name="Find a page or action")
            query.fill(name)
            query.press("Enter")

        def route_is(tab, depth):
            page.wait_for_function(
                """([tab, depth]) => {
                  const params = new URLSearchParams(location.search);
                  return params.get("tab") === tab && params.get("depth") === depth;
                }""",
                arg=[tab, depth],
                timeout=5000,
            )
            assert parse_qs(urlsplit(page.url).query)["repo"] == [repo["id"]]

        def at_start(name):
            heading = page.get_by_role("heading", name=name, exact=True)
            expect(heading).to_be_focused()
            expect(heading).to_be_in_viewport()
            assert page.evaluate("scrollY") == 0

        page.goto(url + "/?atlas=ask&extra=keep#unrelated", wait_until="domcontentloaded", timeout=90000)
        atlas = page.get_by_role("tablist", name="Repository atlas views")
        expect(page.locator(".ask-composer")).to_be_visible(timeout=30000)
        expect(atlas).to_be_hidden()
        route_is("Today", "simple")
        page.get_by_text("Settings", exact=True).click()
        page.get_by_label("Default explanation depth").select_option("technical")
        page.get_by_text("Settings", exact=True).click()
        navigate("Changes")
        route_is("Changes", "technical")
        assert "extra=keep" in page.url and page.url.endswith("#unrelated")
        page.reload()
        expect(page.get_by_role("heading", name="Changes", exact=True)).to_be_visible()
        route_is("Changes", "technical")
        navigate("Explore")
        at_start("What can you do in Fixture?")
        page.get_by_role("button", name="Show briefing & notes").click()
        at_start("Your engineering briefing")
        navigate("Explore")
        at_start("What can you do in Fixture?")

        tabs = atlas.get_by_role("tab")
        expect(tabs).to_have_count(3)
        tabs.first.focus()
        for key, index in [
            ("ArrowRight", 1),
            ("End", 2),
            ("ArrowRight", 0),
            ("ArrowLeft", 2),
            ("Home", 0),
        ]:
            page.keyboard.press(key)
            selected = tabs.nth(index)
            expect(selected).to_be_focused()
            expect(selected).to_have_attribute("aria-selected", "true")
            expect(atlas.locator('[tabindex="0"]')).to_have_count(1)
            panel = page.locator("#" + selected.get_attribute("aria-controls"))
            expect(panel).to_have_attribute("role", "tabpanel")
            expect(panel).to_have_attribute("aria-labelledby", selected.get_attribute("id"))
            expect(panel).to_be_visible()
        page.keyboard.press("Tab")
        expect(panel).to_be_focused()

        page.get_by_role("button", name="Show briefing & notes").click()
        page.get_by_role("button", name="Back to Explore").click()
        at_start("What can you do in Fixture?")
        navigate("Changes")
        page.get_by_role("button", name="Tracked Rules",exact=True).click()
        watch = page.get_by_role("heading", name="Tracked Rules", exact=True)
        expect(watch).to_be_focused()
        route_is("Watch", "technical")
        page.reload()
        expect(watch).to_be_visible()
        navigate("Ask")
        prompt = page.get_by_role("textbox", name="Ask a question about this repository")
        expect(prompt).to_be_focused()
        expect(prompt).to_be_in_viewport()
        page.reload()
        expect(prompt).to_be_visible()
        page.get_by_role("tab", name="Saved Lessons (0)", exact=True).click()
        command("Ask")
        expect(prompt).to_be_focused()
        command("Explore")
        expect(tabs.first).to_have_attribute("aria-selected", "true")
        page.get_by_role("button", name="Show briefing & notes").click()
        command("Ask")
        expect(prompt).to_be_focused()
        for _ in range(2):
            command("Search indexed source")
            search = page.get_by_role("textbox", name="Search terms")
            expect(search).to_be_focused()
            expect(search).to_be_in_viewport()
            search.press("Tab")

        command("Import project")
        expect(page.get_by_role("heading", name="Understand a new project.")).to_be_visible()
        command("Search indexed source")
        expect(search).to_be_focused()
        expect(search).to_be_in_viewport()
        page.goto(url + "/?repo=missing&tab=Changes&depth=detailed")
        expect(page.get_by_role("heading", name="Project unavailable")).to_be_visible()
        assert parse_qs(urlsplit(page.url).query)["repo"] == ["missing"]
        page.get_by_role("button", name="Return to workspace").click()
        route_is("Changes", "detailed")
        page.goto(url + "/?tab=oops&depth=oops")
        expect(prompt).to_be_visible()
        route_is("Today", "technical")
        assert not errors, errors
        assert not writes, writes
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    for width in (390, 1280):
        verify(f"http://127.0.0.1:{args.port}", args.chromium, width)
    print("Workspace navigation passed on phone and desktop.")
