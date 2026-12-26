"""Offline checks for Ask evidence controls and personalized practice."""

import argparse
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from v45_workspace_citation_browser import BASE, CITATION, CODE, FILE, VERS


def verify(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 844})
    page.set_default_timeout(10000)
    errors, questions, exercises = [], [], []
    practice, attempts = [], []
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
        BASE + "/concepts": {"concepts": [topic]},
        BASE + "/curriculum": {"tracks": [], "project_sections": []},
        BASE + "/curriculum/project": {"project": None, "features": [], "architecture": None, "limitations": []},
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
        if path == BASE + "/file-at" and parse_qs(urlsplit(request.url).query).get("path") == ["render.ts"]:
            return route.fulfill(json={**FILE, "id": "helper", "path": "render.ts"})
        if path == BASE + "/files/helper":
            return route.fulfill(json={
                **fixtures[BASE + "/files/" + FILE["id"]],
                "id": "helper", "path": "render.ts", "text": "function render() { return null; }",
            })
        if path == BASE + "/call-trace":
            span = request.post_data_json
            assert span["path"] == FILE["path"] and span["start_line"] == 28
            assert set(span) == {"path", "start_line", "end_line"}
            return route.fulfill(json=[
                {"hop": 1, "caller": "Row", "path": FILE["path"], "line": 28,
                 "callee": "link", "target_path": "link.ts", "target_line": 28, "inferred": False},
                {"hop": 2, "caller": "link", "path": "link.ts", "line": 29,
                 "callee": "render", "target_path": "render.ts", "target_line": 28, "inferred": True},
            ])
        if path == BASE + "/mastery-evidence":
            items = [] if len(attempts) < 3 else [{
                "concept_id": "functions", "concept_name": "Functions", "state": "practiced",
                "mastery_supported": False, "unmet_mastery_criteria": [], "limitations": [],
                "review": {"status": "scheduled", "due_at": None, "overdue_hours": None},
                "evidence": {"assessment_attempts": 2, "assessment_passes": 0,
                             "independent_spacing_hours": None, "assisted_assessment_passes": 0,
                             "distinct_independent_exercises_passed": 0,
                             "reflection_attempts": 0, "reflection_passes": 0,
                             "latest_attempt_correct": False, "latest_attempt_independent": True},
            }]
            return route.fulfill(json={"version_id": VERS["id"], "items": items,
                                       "criteria_policy": {"note": "Practice evidence only."}})
        if path == BASE + "/questions":
            questions.append(request.post_data_json)
            if len(questions) == 3:
                return route.fulfill(json={
                    "mode": "extractive",
                    "answer": "Local source matches.",
                    "generation_error": "Rate limited",
                    "diagnostics": {"provider_error": {"status": 429, "retry_after_seconds": 60}},
                    "insufficient_evidence": True,
                    "citations": [CITATION],
                })
            if len(questions) > 1:
                return route.fulfill(
                    json={
                        "insufficient_evidence": True,
                        "answer": "Unknown.",
                        "citations": [],
                    }
                )
            return route.fulfill(
                json={
                    "answer": "The row links to its destination.",
                    "citations": [
                        {**CITATION, "end_line": 29},
                        {**CITATION, "path": "link.ts", "id": "target"},
                    ],
                    "diagnostics": {
                        "semantic_coverage": {"indexed": 4, "total": 10},
                        "call_links": [
                            {
                                "from_path": FILE["path"],
                                "from_line": 28,
                                "to_path": "link.ts",
                                "to_line": 28,
                                "support": "inferred",
                            }
                        ],
                    },
                }
            )
        if path == "/api/v1/assessments/answer-quiz/attempts":
            attempts.append(request.post_data_json)
            if len(attempts) == 1:
                return route.fulfill(status=503, json={"message": "Lost response"})
            return route.fulfill(json={
                "correct": False,
                "expected_answer": "Nothing",
                "feedback": "The false branch returns null.",
            })
        if path == "/api/v1/assessments" and "start_line" in request.post_data_json:
            practice.append(request.post_data_json)
            if len(practice) == 1:
                return route.fulfill(status=422, json={"detail": "No prediction."})
            return route.fulfill(json={
                "id": "answer-quiz",
                "version_id": VERS["id"],
                "prompt": "What renders without a URL?",
                "choices": [{"id": "1", "label": "A blank link"}, {"id": "2", "label": "Nothing"}],
                "evidence": [CITATION],
            })
        if path == "/api/v1/assessments/quiz/attempts":
            attempts.append(request.post_data_json)
            return route.fulfill(json={
                "correct": False,
                "expected_answer": "False",
                "feedback": "The limit excludes equality.",
                "hints_used": 0,
                "rubric": [],
            })
        if path == "/api/v1/assessments":
            exercises.append(request.post_data_json)
            return route.fulfill(
                json={
                    "id": "quiz",
                    "prompt": "Is seats < 3 when seats is 3?",
                    "comparison": {"operand": "seats", "operator": "<", "target": 3},
                    "choices": [{"id": "1", "label": "False"}, {"id": "2", "label": "True"}],
                    "evidence": [],
                    "hint_count": 0,
                }
            )
        if path in fixtures:
            return route.fulfill(json=fixtures[path])
        return route.fulfill(status=404, json={"message": "No fixture"})

    page.route("**/*", replay)
    page.goto(url + "/?atlas=ask", wait_until="domcontentloaded")
    prompt = page.get_by_role("textbox", name="Ask a question about this repository")
    page.get_by_label("Next answer", exact=True).select_option("technical")
    prompt.fill("How does the row work?")
    prompt.press("Enter")
    expect(page.get_by_text("Semantic search covered", exact=False)).to_be_visible()
    assert questions[0]["depth"] == "technical"
    assert questions[0]["hosted_free"] is True and "local_only" not in questions[0]
    assert not practice
    page.get_by_text("Practice this answer", exact=True).first.click()
    note = page.get_by_label("Explain the outcome in your own words").first
    note.fill("I expect the URL to be optional.")
    page.get_by_text("Check my explanation", exact=True).first.click()
    page.get_by_label("Name the input or starting state").first.check()
    expect(page.get_by_text("Still unchecked: Explain the relevant", exact=False)).to_be_visible()
    page.get_by_label("A blank link").check()
    assert practice == [
        {"category": category, "version_id": VERS["id"], "path": FILE["path"],
         "start_line": 28, "end_line": 29}
        for category in ("predict", "explain")
    ]
    assert not attempts
    page.get_by_role("button", name="Submit answer", exact=True).click()
    page.get_by_role("button", name="Retry submission").click()
    expect(page.get_by_text("The false branch returns null.")).to_be_visible()
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    assert attempts[0]["answer"] == "1" and attempts[0]["idempotency_key"]
    inspect = page.get_by_role("button", name="Inspect source at").first
    expect(inspect).to_contain_text(":28–28")
    inspect.click()
    expect(page.locator('[aria-current="location"]')).to_contain_text("Read more")
    page.keyboard.press("Escape")
    expect(note).to_have_value("I expect the URL to be optional.")
    expect(page.get_by_text("Expected answer: Nothing")).to_be_visible()
    page.get_by_text("Practice this answer", exact=True).first.click()
    page.get_by_text("Trace calls in the cited code").click()
    expect(page.get_by_text("may call (inferred)")).to_be_visible()
    page.get_by_role("button", name=FILE["path"] + ":28", exact=True).click()
    expect(page.locator('[aria-current="location"]')).to_contain_text("Read more")
    page.keyboard.press("Escape")
    expect(note).to_have_value("I expect the URL to be optional.")
    page.get_by_role("button", name="Explore calls from this source").click()
    expect(page.get_by_role("button", name="Previous call")).to_be_disabled()
    page.get_by_role("button", name="Next call").click()
    expect(page.get_by_text("Call 2 of 2", exact=False)).to_be_visible()
    expect(page.get_by_role("button", name="Next call")).to_be_disabled()
    page.get_by_role("button", name="render (").click()
    expect(page.locator('[aria-current="location"]')).to_contain_text("function render")
    page.keyboard.press("Escape")
    expect(page.get_by_text("Call 2 of 2", exact=False)).to_be_visible()
    prompt.fill("What if that fails?")
    context = page.get_by_text("Including the previous question", exact=False)
    expect(context).to_contain_text("How does the row work?")
    page.get_by_role("button", name="Clear file preference").click()
    expect(context).to_have_count(0)
    page.get_by_role("button", name="Prefer render.ts").click()
    expect(context).to_be_visible()
    prompt.press("Enter")
    expect(page.get_by_text("More evidence needed.")).to_be_visible()
    assert questions[-1]["preferred_line"] == 28 and "path_prefix" not in questions[-1]
    assert questions[-1]["preferred_path"] == "render.ts"
    assert questions[-1]["prior_question"] == "How does the row work?"
    expect(note).to_be_hidden()
    page.get_by_role("button", name="Show earlier answers").click()
    page.get_by_text("Practice this answer", exact=True).first.click()
    expect(note).to_have_value("I expect the URL to be optional.")
    page.get_by_role("button", name="Hide earlier answers").click()
    prompt.fill("Explain link rendering")
    prompt.press("Enter")
    expect(page.get_by_text("Retry after", exact=False)).to_be_visible()
    prompt.fill("Keep this draft")
    page.get_by_role("button", name="Use local search for now").click()
    expect(prompt).to_have_value("Keep this draft")
    expect(page.get_by_label("Answer source")).to_have_value("local")
    assert len(questions) == 3
    assert page.evaluate("localStorage.getItem('understood.ask.hostedSource')") != "local"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    page.goto(url + "/?tab=Knowledge", wait_until="domcontentloaded")
    expect(page.get_by_text("Continue learning · Functions")).to_be_visible()
    page.get_by_role("button", name="Dismiss suggestion").click()
    expect(page.get_by_text("Continue learning · Functions")).to_have_count(0)
    page.get_by_role("button", name="Practice", exact=True).click()
    page.get_by_role("button", name="Functions", exact=True).and_(
        page.locator("[aria-pressed]")
    ).click()
    page.get_by_label("Difficulty").first.select_option("hard")
    page.get_by_role("button", name="Generate assessment").click()
    question = page.get_by_text("Is seats < 3 when seats is 3?")
    expect(question).to_be_visible()
    assert (
        exercises[0]["difficulty"] == "hard"
        and exercises[0]["concept_id"] == "functions"
    )
    explorer = page.get_by_text("Try another input", exact=True)
    expect(explorer).to_have_count(0)
    page.get_by_role("radio", name="True", exact=True).check()
    page.get_by_role("button", name="Submit answer", exact=True).click()
    expect(page.get_by_text("You chose True. The strict comparison < excludes the boundary 3.")).to_be_visible()
    explorer.click()
    expect(page.get_by_text("3 < 3 evaluates to False")).to_be_visible()
    page.get_by_label("Value of seats").select_option(label="2")
    expect(page.get_by_text("2 < 3 evaluates to True")).to_have_count(0)
    page.get_by_role("button", name="Predict False").click()
    expect(page.get_by_text("2 < 3 evaluates to True")).to_be_visible()
    expect(page.get_by_text("Your prediction was different.")).to_be_visible()
    page.get_by_label("Value of seats").select_option(label="4")
    expect(page.get_by_text("4 < 3 evaluates to False")).to_have_count(0)
    page.get_by_role("button", name="Predict False").click()
    expect(page.get_by_text("You predicted it.")).to_be_visible()
    expect(page.get_by_text("The limit excludes equality.")).to_be_visible()
    assert len(attempts) == 3
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="Any concept").click()
    expect(explorer).to_have_count(0)
    expect(question).to_have_count(0)
    expect(page.get_by_text("You missed 2 of 2", exact=False)).to_be_visible()
    assert len(exercises) == 1
    page.get_by_role("button", name="Try suggested exercise (easy)").click()
    expect(question).to_be_visible()
    assert exercises[-1] == {"version_id": VERS["id"], "concept_id": "functions",
                             "category": "explain", "difficulty": "easy"}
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
    print("Ask and Learn passed on phone and desktop.")
