"""Check answer hierarchy and Code Guide navigation on a local web app without inference."""

import argparse
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from v45_workspace_citation_browser import BASE, CITATION, CODE, FILE, PROJECT, VERS


def verify(url, chromium, width):
    questions = ["How does a row render?", "When does the row show a link?"]
    asked = []
    opened = []
    pending = []
    errors = []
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
        BASE + "/development": {"groups": [], "state": "first_use", "limitations": []},
        BASE + "/learning": {"states": {}, "reviews": [], "attempts": [], "recent": []},
        BASE + "/intelligence/capability-map": {
            "entries": {key: [] for key in ("screen", "api", "worker", "command", "function")},
        },
        BASE + "/intelligence/areas": {"areas": [], "truncated": False},
        BASE + "/concepts": {"concepts": []},
        BASE + "/files": [FILE],
        BASE + "/file-at": FILE,
        BASE + "/files/" + FILE["id"]: {
            **FILE,
            "text": CODE,
            "start_line": 28,
            "end_line": 28,
            "total_lines": 50,
        },
    }

    def replay(route):
        req = route.request
        if not req.url.startswith(url + "/"):
            return route.abort()
        path = urlsplit(req.url).path
        if path == BASE + "/questions" and req.method == "POST":
            asked.append(req.post_data_json["question"])
            return route.fulfill(
                json={
                    "answer": f"Answer {len(asked)}",
                    "citations": [CITATION],
                    "teaching": [{"kind": "decision", "claim_indices": [0]}],
                    "claims": [
                        {"text": "A URL enables the link.", "citation_ids": [CITATION["id"]]}
                    ],
                }
            )
        if path == BASE + "/intelligence/project" and req.method == "GET":
            pending.append(route)
            return
        if path == BASE + "/file-at":
            opened.append(parse_qs(urlsplit(req.url).query)["path"][0])
        if path.startswith("/api/"):
            if path in fixtures and req.method == "GET":
                return route.fulfill(json=fixtures[path])
            return route.fulfill(status=404, json={"message": "No fixture"})
        route.continue_()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chromium)
        page = browser.new_page(viewport={"width": width, "height": 844})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", replay)
        page.goto(url, wait_until="domcontentloaded", timeout=90000)
        page.get_by_role("tab", name="Ask & Saved Lessons").click(timeout=30000)
        qa = page.get_by_role("region", name="Ask the codebase and saved lessons")
        prompt = qa.get_by_role("textbox")
        turns = qa.get_by_role("article")
        for number, question in enumerate(questions, 1):
            prompt.fill(question)
            prompt.press("Enter")
            expect(turns).to_have_count(number)

        expect(turns.first).to_contain_text("Latest answer")
        expect(turns.first.get_by_role("heading", name=questions[1])).to_be_visible()
        expect(turns.last.get_by_role("heading", name=questions[0])).to_be_visible()
        content = turns.first.inner_text()
        assert (
            content.index("Answer 2")
            < content.index("Cited source")
            < content.index("Learn from this answer")
        )
        turns.first.get_by_role("button", name=f"{FILE['path']}:28–28", exact=True).first.click()
        inspector = page.get_by_role("dialog", name=f"Source code inspector for {FILE['path']}")
        expect(inspector).to_contain_text("Source Inspector · Line 28")
        expect(inspector.locator("code")).to_contain_text("Read more")
        assert asked == questions and opened == [FILE["path"]]
        page.get_by_role("button", name="Close source inspector").click()

        # Force one pending render before data arrives to catch hook-order errors.
        with page.expect_request("**/intelligence/project?*"):
            page.get_by_role("button", name="Open Code Guide", exact=True).click()
        expect(page.get_by_text("Reading indexed project evidence…")).to_be_visible()
        pending.pop().fulfill(json=PROJECT)
        overview = page.get_by_role("heading", name="Project overview", exact=True)
        expect(overview).to_be_visible()
        page.get_by_role("tab", name="Technical & Source").click()
        expect(page.get_by_role("heading", name="Technology and source")).to_be_visible()
        page.get_by_role("tab", name="Overview & Capabilities").click()
        expect(overview).to_be_visible()
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    for width in (390, 1280):
        verify(f"http://127.0.0.1:{args.port}", args.chromium, width)
    print("Cited answers and Code Guide navigation passed on phone and desktop.")
