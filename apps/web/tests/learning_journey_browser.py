"""Offline browser checks for the Learn curriculum and source-grounded lesson journey."""

import argparse
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from v45_workspace_citation_browser import BASE, CITATION, CODE, FILE, VERS

ALT_FILE = {"id": "alt-file", "path": "src/alt.tsx", "language": "tsx"}
ALT_CODE = "export function formatLabel(name: string) { return name.trim(); }"
SERVER_FILE = {"id": "server-file", "path": "src/server.py", "language": "python"}
SERVER_CODE = "def start():\n    return 'ready'\n"


def _make_lesson(depth: str, path: str, line: int):
    is_technical = depth == "technical"
    evidence_id = "alt-evidence" if path == ALT_FILE["path"] else "link-evidence"
    excerpt = ALT_CODE if path == ALT_FILE["path"] else CODE
    return {
        "concept": {
            "id": "functions",
            "name": "Functions",
            "description": "Call reusable code with inputs and a return value.",
            "aliases": [],
        },
        "outline": {
            "definition": "A named unit of reusable behavior.",
            "explanation": (
                "Technical overview of how parameters bind to the call frame."
                if is_technical
                else "A function groups steps under a name so you can reuse them."
            ),
            "example": (
                "function add(a: number, b: number) { return a + b; }"
                if is_technical
                else "A toaster takes bread and returns toast."
            ),
            "observation": (
                "Technical observation: formatLabel trims its string parameter."
                if is_technical
                else "This example trims extra spaces from a label name."
            ),
            "evidence_id": evidence_id,
            "walkthrough": [
                (
                    "Inspect the typed parameter signature before the return statement."
                    if is_technical
                    else "Read the input name passed into the function."
                ),
                (
                    "Trace the return value produced by calling name.trim()."
                    if is_technical
                    else "Notice what the function hands back to its caller."
                ),
            ],
            "limitation": "Derived from indexed source without AI generation.",
        },
        "evidence": [
            {
                "id": evidence_id,
                "path": path,
                "start_line": line,
                "end_line": line,
                "observation": "Defines the function shown in this lesson.",
                "content": excerpt,
                "partial": not is_technical,
            }
        ],
        "generation": (
            {
                "status": "unavailable",
                "cached": False,
                "message": "AI lesson generation is unavailable for this repository.",
                "data": None,
            }
            if is_technical
            else {
                "status": "not_requested",
                "cached": False,
                "message": None,
                "data": None,
            }
        ),
        "exercise": {
            "id": "fn-reflect-1",
            "prompt": "In your own words, what does this function return?",
            "hint": "Look at the string method called in the return statement.",
        },
        "capabilities": [],
        "changed_paths": [],
        "projects": [{"id": "fixture-repository", "name": "Fixture"}],
        "related": [
            {
                "id": "variables",
                "name": "Variables",
                "prerequisite": True,
                "indexed": False,
            }
        ],
        "saved_walkthrough": None,
    }


def _assert_fits_viewport(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def verify(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 844})
    page.set_default_timeout(10000)
    errors = []
    lesson_requests = []
    activity_requests = []
    reflection_requests = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    topics = [
        {
            "id": "variables",
            "name": "Variables",
            "description": "Store values by name.",
            "category": "Programming",
            "aliases": [],
            "prerequisites": [],
            "evidence": [CITATION],
        },
        {
            "id": "functions",
            "name": "Functions",
            "description": "Call a function.",
            "category": "Programming",
            "aliases": [],
            "prerequisites": ["variables"],
            "evidence": [CITATION],
        },
    ]

    activity_state = {
        "states": {"functions": "explored"},
        "reviews": [],
        "attempts": [],
        "recent": [{"id": "functions", "name": "Functions"}],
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
        BASE + "/learning": activity_state,
        BASE + "/concepts": {"concepts": topics},
        BASE + "/curriculum": {
            "coverage_partial": True,
            "project_sections": [
                {
                    "id": "entry-points",
                    "name": "Entry points",
                    "entries": [
                        {
                            "id": "start-server",
                            "name": "Start server",
                            "description": "Boots the fixture app.",
                            "source": {"path": SERVER_FILE["path"], "line": 1},
                            "surface": "entry",
                        }
                    ],
                }
            ],
            "tracks": [
                {
                    "id": "core",
                    "name": "Core concepts",
                    "topics": [
                        {
                            "id": "variables",
                            "name": "Variables",
                            "description": "Store values by name.",
                            "prerequisites": [],
                            "state": "not_started",
                            "source": {"path": FILE["path"], "line": 10},
                        },
                        {
                            "id": "functions",
                            "name": "Functions",
                            "description": "Call reusable logic.",
                            "prerequisites": ["variables"],
                            "state": "explored",
                            "source": {"path": FILE["path"], "line": 28},
                            "examples": [
                                {"path": FILE["path"], "line": 28},
                                {"path": ALT_FILE["path"], "line": 42},
                            ],
                        },
                    ],
                }
            ],
        },
        BASE + "/curriculum/project": {
            "project": None,
            "features": [],
            "architecture": None,
            "limitations": [],
        },
        BASE + "/knowledge-map": {"nodes": []},
        BASE + "/development": {"groups": [], "state": "first_use", "limitations": []},
        BASE + "/intelligence/capability-map": {
            "entries": {
                k: [] for k in ("screen", "api", "worker", "command", "function")
            },
        },
        BASE + "/visual-decisions": {"examples": []},
        BASE + "/file-at": FILE,
        BASE + "/files/" + FILE["id"]: {
            **FILE,
            "text": CODE,
            "start_line": 28,
            "end_line": 28,
            "total_lines": 28,
        },
        BASE + "/files/" + ALT_FILE["id"]: {
            **ALT_FILE,
            "text": ALT_CODE,
            "start_line": 42,
            "end_line": 42,
            "total_lines": 42,
        },
        BASE + "/files/" + SERVER_FILE["id"]: {
            **SERVER_FILE,
            "text": SERVER_CODE,
            "start_line": 1,
            "end_line": 2,
            "total_lines": 2,
        },
        "/api/v1/progress": {"items": []},
        "/api/v1/reviews": {"items": []},
    }

    def replay(route):
        request = route.request
        if not request.url.startswith(url + "/"):
            return route.abort()
        parsed = urlsplit(request.url)
        path = parsed.path
        params = parse_qs(parsed.query)
        if not path.startswith("/api/"):
            return route.continue_()

        if path == BASE + "/learning/functions" and request.method == "GET":
            depth = params.get("depth", ["simple"])[0]
            source_path = params.get("path", [FILE["path"]])[0]
            line = int(params.get("line", ["28"])[0])
            lesson_requests.append({"depth": depth, "path": source_path, "line": line})
            return route.fulfill(json=_make_lesson(depth, source_path, line))

        if path == BASE + "/learning/functions/activity" and request.method == "POST":
            activity_requests.append(request.post_data_json)
            return route.fulfill(json=activity_state)

        if (
            path == BASE + "/learning/functions/reflections"
            and request.method == "POST"
        ):
            payload = request.post_data_json
            reflection_requests.append(payload)
            return route.fulfill(
                json={
                    "id": payload["attempt_id"],
                    "concept_id": "functions",
                    "concept_name": "Functions",
                    "version_id": VERS["id"],
                    "created_at": "2026-12-21T12:00:00Z",
                    "details": {
                        "answer": payload["answer"],
                        "exercise": {
                            "prompt": "In your own words, what does this function return?"
                        },
                        "criteria": {
                            "trim": "Identifies that surrounding whitespace is removed."
                        },
                        "focus": {"path": payload["path"], "line": payload["line"]},
                        "evaluation": {
                            "status": "generated",
                            "cached": False,
                            "message": None,
                            "data": {
                                "outcome": "correct",
                                "feedback": "You explained the trimmed return value clearly.",
                                "next_step": "Check where formatLabel is called next.",
                                "evidence_ids": ["alt-evidence"],
                                "results": [
                                    {
                                        "id": "trim",
                                        "status": "met",
                                        "explanation": "You noted that name.trim() strips whitespace.",
                                    }
                                ],
                            },
                        },
                    },
                }
            )

        if path in fixtures:
            return route.fulfill(json=fixtures[path])
        return route.fulfill(status=404, json={"message": "No fixture"})

    page.route("**/*", replay)

    # 1. Start on Ask with an existing draft so SPA navigation preserves it.
    existing_draft = "How is the cache cleared?"
    page.goto(url + "/?atlas=ask", wait_until="domcontentloaded")
    prompt = page.get_by_role("textbox", name="Ask a question about this repository")
    prompt.fill(existing_draft)
    expect(prompt).to_have_value(existing_draft)
    _assert_fits_viewport(page)

    # 2. Navigate to Learn / Knowledge tab and verify learning path details.
    menu = page.get_by_role("button", name="Menu", exact=True)
    if menu.is_visible():
        menu.click()
    nav = page.get_by_role("navigation", name="Project navigation")
    nav.get_by_role("button", name="Learn", exact=True).click()
    expect(page.get_by_role("heading", name="Your learning path")).to_be_visible()
    expect(
        page.get_by_text("This learning path covers only part of the indexed project.")
    ).to_be_visible()
    expect(page.get_by_role("heading", name="Entry points")).to_be_visible()
    expect(page.get_by_role("heading", name="Core concepts")).to_be_visible()
    expect(page.get_by_text("0 / 2 practiced")).to_be_visible()
    expect(page.get_by_text("Prerequisites: Variables")).to_be_visible()
    _assert_fits_viewport(page)

    # 3. Choose an alternate source example for the topic.
    page.get_by_text("Choose another example", exact=True).click()
    with page.expect_response("**/learning/functions/activity"):
        page.get_by_role(
            "button", name=f"Open Functions example at {ALT_FILE['path']}:42"
        ).click()
    expect(page.get_by_role("heading", name="Functions", exact=True)).to_be_visible()
    assert lesson_requests[0] == {
        "depth": "simple",
        "path": ALT_FILE["path"],
        "line": 42,
    }
    assert activity_requests == [{"action": "explored", **lesson_requests[0]}]

    # 4. Verify source-grounded fallback when no AI lesson has been generated.
    expect(page.get_by_text("From indexed source", exact=True)).to_be_visible()
    expect(
        page.get_by_role("button", name="Generate contextual lesson")
    ).to_be_visible()
    walkthrough = page.get_by_role("region", name="Source walkthrough")
    expect(walkthrough.get_by_text("Explore the source")).to_be_visible()
    expect(
        walkthrough.get_by_text("General example · A toaster takes bread", exact=False)
    ).to_be_visible()
    expect(
        walkthrough.get_by_text("This example trims extra spaces from a label name.")
    ).to_be_visible()
    excerpt = page.get_by_role("region", name="Selected source excerpt")
    expect(excerpt.get_by_text("The excerpt is shortened.", exact=False)).to_be_visible()
    expect(
        excerpt
    ).to_contain_text("formatLabel")
    expect(
        walkthrough.get_by_text("Derived from indexed source without AI generation.")
    ).to_be_visible()
    _assert_fits_viewport(page)

    # 5. Practice / reflection submission and AI feedback display.
    page.get_by_role("button", name="Show hint", exact=True).click()
    expect(
        page.get_by_text("Look at the string method called in the return statement.")
    ).to_be_visible()
    explanation = page.get_by_label("Your explanation")
    answer_text = "It returns the name with surrounding whitespace trimmed."
    explanation.fill(answer_text)
    page.get_by_label("Request AI feedback", exact=False).check()
    page.get_by_role("button", name="Submit for feedback").click()
    feedback = page.get_by_role("status", name="Reflection feedback")
    expect(feedback.get_by_text("Demonstrated in this exercise")).to_be_visible()
    expect(
        feedback.get_by_text("You explained the trimmed return value clearly.")
    ).to_be_visible()
    expect(feedback.get_by_text("Understood", exact=True)).to_be_visible()
    expect(
        feedback.get_by_text("Next exploration · Check where formatLabel is called next.")
    ).to_be_visible()
    expect(explanation).to_have_value("")
    assert len(reflection_requests) == 1
    assert reflection_requests[0]["depth"] == "simple"
    assert reflection_requests[0]["evaluate"] is True
    assert reflection_requests[0]["path"] == ALT_FILE["path"]
    assert reflection_requests[0]["line"] == 42
    assert reflection_requests[0]["answer"] == answer_text
    assert reflection_requests[0]["exercise_id"] == "fn-reflect-1"

    # 6. Change depth to technical and verify lesson updates to unavailable fallback.
    page.get_by_label("Lesson depth", exact=True).select_option("technical")
    expect(page.get_by_text("AI lesson unavailable", exact=True)).to_be_visible()
    expect(
        page.get_by_text("AI lesson generation is unavailable for this repository.")
    ).to_be_visible()
    expect(
        page.get_by_text(
            "Technical observation: formatLabel trims its string parameter."
        )
    ).to_be_visible()
    expect(
        page.get_by_role("button", name="Generate contextual lesson")
    ).to_have_count(0)
    expect(page.get_by_label("Request AI feedback", exact=False)).to_have_count(0)
    assert lesson_requests[-1] == {
        "depth": "technical",
        "path": ALT_FILE["path"],
        "line": 42,
    }
    _assert_fits_viewport(page)

    # 7. Ask about this lesson must preserve the existing draft and carry depth.
    page.get_by_role("button", name="Ask about this lesson").click()
    ask_prompt = page.get_by_role(
        "textbox", name="Ask a question about this repository"
    )
    expect(ask_prompt).to_have_value(existing_draft)
    expected_question = (
        f"Explain Functions in {ALT_FILE['path']}:42 at technical depth. "
        "How does it work in this project?"
    )
    expect(
        page.get_by_text(
            "Your existing draft is preserved. Suggested lesson question:"
        )
    ).to_be_visible()
    expect(page.get_by_text(expected_question, exact=True)).to_be_visible()
    expect(page.get_by_text("Depth: technical", exact=True)).to_be_visible()
    page.get_by_role("button", name="Replace draft with lesson question").click()
    expect(ask_prompt).to_have_value(expected_question)
    expect(page.get_by_label("Next answer", exact=True)).to_have_value("technical")
    expect(
        page.get_by_text(
            "Your existing draft is preserved. Suggested lesson question:"
        )
    ).to_have_count(0)
    _assert_fits_viewport(page)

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
    print("Learning journey passed on phone and desktop.")
