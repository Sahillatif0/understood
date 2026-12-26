"""Offline browser checks for Ask about this lesson source scope, draft preservation, and return path."""

import argparse
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from v45_workspace_citation_browser import BASE, CITATION, FILE, VERS


def verify(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 844})
    page.set_default_timeout(10000)
    errors, questions = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))

    topic = {
        "id": "functions",
        "name": "Functions",
        "description": "Call a function.",
        "category": "Programming",
        "aliases": [],
        "prerequisites": [],
        "evidence": [CITATION],
    }
    lesson_payload = {
        "concept": {
            "id": "functions",
            "name": "Functions",
            "description": "Call a function.",
            "aliases": [],
        },
        "evidence": [
            {
                "id": "ev-1",
                "path": FILE["path"],
                "start_line": 28,
                "end_line": 28,
                "observation": "Calls the target function.",
                "content": "function run() { return true; }",
            }
        ],
        "generation": {
            "status": "unavailable",
            "cached": False,
            "message": None,
            "data": None,
        },
        "exercise": {
            "id": "ex-1",
            "prompt": "Explain what run returns.",
            "hint": "Look at the return statement.",
        },
        "capabilities": [],
        "changed_paths": [],
        "projects": [],
        "related": [],
        "saved_walkthrough": None,
    }
    fixtures = {
        "/api/v1/repositories": [
            {
                "id": "fixture-repository",
                "name": "Fixture",
                "source_kind": "github",
                "source_key": "test/fixture",
                "latest_version": VERS,
            }
        ],
        "/api/v1/repositories/fixture-repository/versions": [VERS],
        "/api/v1/experience/settings": {"source_sharing": False},
        BASE + "/learning": {
            "states": {"functions": "explored"},
            "reviews": [],
            "attempts": [],
            "recent": [{"id": "functions", "name": "Functions"}],
        },
        BASE + "/learning/functions": lesson_payload,
        BASE + "/learning/functions/activity": {
            "states": {"functions": "explored"},
            "reviews": [],
            "attempts": [],
            "recent": [{"id": "functions", "name": "Functions"}],
        },
        BASE + "/concepts": {"concepts": [topic]},
        BASE + "/curriculum": {"tracks": [], "project_sections": []},
        BASE + "/curriculum/project": {
            "project": None,
            "features": [],
            "architecture": None,
            "limitations": [],
        },
        BASE + "/knowledge-map": {"nodes": [], "edges": [], "related": []},
        BASE + "/development": {"groups": [], "state": "first_use", "limitations": []},
        BASE + "/intelligence/capability-map": {
            "entries": {
                k: [] for k in ("screen", "api", "worker", "command", "function")
            },
        },
        BASE + "/visual-decisions": {"examples": []},
        "/api/v1/progress": {"items": []},
        "/api/v1/reviews": {"items": []},
    }

    def replay(route):
        request = route.request
        if not request.url.startswith(url + "/"):
            return route.abort()
        path = urlsplit(request.url).path
        if not path.startswith("/api/"):
            return route.continue_()
        if path == BASE + "/questions":
            questions.append(request.post_data_json)
            return route.fulfill(
                json={
                    "mode": "qa",
                    "answer": "It runs the fixture helper.",
                    "citations": [CITATION],
                    "insufficient_evidence": False,
                }
            )
        if path in fixtures:
            return route.fulfill(json=fixtures[path])
        return route.fulfill(status=404, json={"message": f"No fixture: {path}"})

    page.route("**/*", replay)

    # 1. Clean session: carries lesson source scope and depth, keeps Back to lesson after ask.
    page.goto(url + "/?tab=Knowledge", wait_until="domcontentloaded")
    page.get_by_role("button", name="Concepts", exact=True).click()
    page.get_by_role("button", name="Functions", exact=True).first.click()
    expect(page.get_by_role("heading", name="Functions", exact=True)).to_be_visible()
    page.get_by_label("Lesson depth").select_option("technical")
    page.get_by_role("button", name="Ask about this lesson").click()

    prompt = page.get_by_role("textbox", name="Ask a question about this repository")
    expect(prompt).to_have_value(
        f"Explain Functions in {FILE['path']}:28 at technical depth. How does it work in this project?"
    )
    expect(page.get_by_label("Next answer", exact=True)).to_have_value("technical")
    expect(page.get_by_text(f"Prioritizing: {FILE['path']} (line 28)")).to_be_visible()
    expect(page.get_by_role("button", name="Back to lesson")).to_be_visible()

    prompt.press("Enter")
    expect(page.get_by_text("It runs the fixture helper.")).to_be_visible()
    assert questions[0]["depth"] == "technical"
    assert questions[0]["preferred_path"] == FILE["path"]
    assert questions[0]["preferred_line"] == 28
    expect(page.get_by_role("button", name="Back to lesson")).to_be_visible()

    page.get_by_role("button", name="Back to lesson").click()
    expect(page.get_by_role("heading", name="Functions", exact=True)).to_be_visible()
    expect(page.get_by_label("Lesson depth")).to_have_value("technical")

    # 2. Existing draft and explicit depth are preserved; user can explicitly replace or clear scope.
    menu = page.get_by_role("button", name="Menu", exact=True)
    if menu.is_visible():
        menu.click()
    page.get_by_role("button", name="Ask", exact=True).click()
    page.get_by_label("Next answer", exact=True).select_option("simple")
    prompt.fill("My existing draft")

    if menu.is_visible():
        menu.click()
    page.get_by_role("button", name="Learn", exact=True).click()
    expect(page.get_by_role("heading", name="Functions", exact=True)).to_be_visible()
    page.get_by_label("Lesson depth").select_option("technical")
    page.get_by_role("button", name="Ask about this lesson").click()

    expect(prompt).to_have_value("My existing draft")
    expect(page.get_by_label("Next answer", exact=True)).to_have_value("simple")
    expect(
        page.get_by_text("Your existing draft is preserved. Suggested lesson question:")
    ).to_be_visible()
    expect(
        page.get_by_text(f"Preferred source: {FILE['path']}:28")
    ).to_be_visible()
    expect(page.get_by_role("button", name="Back to lesson")).to_be_visible()

    page.get_by_role("button", name="Replace draft with lesson question").click()
    expect(page.get_by_label("Next answer", exact=True)).to_have_value("technical")
    expect(page.get_by_text(f"Prioritizing: {FILE['path']} (line 28)")).to_be_visible()

    page.get_by_role("button", name="Clear file preference").click()
    prompt.press("Enter")
    expect(page.get_by_text("It runs the fixture helper.").first).to_be_visible()
    assert len(questions) == 2
    assert "preferred_path" not in questions[1]
    assert "path_prefix" not in questions[1]

    page.get_by_role("button", name="Back to lesson").click()
    expect(page.get_by_role("heading", name="Functions", exact=True)).to_be_visible()
    expect(page.get_by_label("Lesson depth")).to_have_value("technical")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        for width in (390, 1280):
            verify(browser, f"http://127.0.0.1:{args.port}", width)
        browser.close()
    print("Lesson Ask bridge passed on phone and desktop.")
