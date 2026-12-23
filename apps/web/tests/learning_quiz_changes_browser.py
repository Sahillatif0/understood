"""Offline Playwright E2E test for multi-question quiz and Learn from Changes."""

import argparse
import json
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

REPO_ID = "fixture-repository"
REPO_ROOT = f"/api/v1/repositories/{REPO_ID}"

VERS_V3 = {
    "id": "fixture-v3",
    "commit_sha": "3333333333333333333333333333333333333333",
    "branch": "main",
    "published_at": "2026-12-21T00:00:00Z",
}
VERS_V2 = {
    "id": "fixture-v2",
    "commit_sha": "2222222222222222222222222222222222222222",
    "branch": "main",
    "published_at": "2026-12-20T00:00:00Z",
}
VERS_V1 = {
    "id": "fixture-v1",
    "commit_sha": "1111111111111111111111111111111111111111",
    "branch": "main",
    "published_at": "2026-12-19T00:00:00Z",
}
SNAPSHOTS = [VERS_V3, VERS_V2, VERS_V1]

FILTER_FILE = {"id": "filter-file", "path": "src/filter.py", "language": "python"}
FILTER_CODE_V3 = "\n".join(
    [
        "def active_items(items):",
        "    if not items:",
        "        return []",
        "    return [item for item in items if item.get('active')]",
    ]
)
FILTER_CODE_V2 = "\n".join(
    [
        "def active_items(items):",
        "    return [item for item in items if not item.get('active')]",
    ]
)
AUTH_FILE = {"id": "auth-file", "path": "src/auth.py", "language": "python"}
AUTH_CODE = "\n".join(
    [
        "def is_authorized(user):",
        "    if user is None:",
        "        return False",
        "    return bool(user.get('verified'))",
    ]
)
TEST_FILE = {"id": "test-filter-file", "path": "tests/test_filter.py", "language": "python"}
TEST_CODE = "\n".join(
    [
        "def test_active_items():",
        "    assert active_items([{'active': True}]) == [{'active': True}]",
    ]
)

BASE_V3 = f"{REPO_ROOT}/versions/{VERS_V3['id']}"
CITATION_FILTER_AFTER = {
    "id": "cit-filter-after",
    "side": "after",
    "path": FILTER_FILE["path"],
    "version_id": VERS_V3["id"],
    "start_line": 2,
    "end_line": 4,
    "content": "\n".join(FILTER_CODE_V3.splitlines()[1:4]),
}
CITATION_FILTER_BEFORE = {
    "id": "cit-filter-before",
    "side": "before",
    "path": FILTER_FILE["path"],
    "version_id": VERS_V2["id"],
    "start_line": 2,
    "end_line": 2,
    "content": FILTER_CODE_V2.splitlines()[1],
}
CITATION_TEST_AFTER = {
    "id": "cit-test-after",
    "side": "after",
    "path": TEST_FILE["path"],
    "version_id": VERS_V3["id"],
    "start_line": 1,
    "end_line": 2,
    "content": TEST_CODE,
}
CITATION_AUTH_AFTER = {
    "id": "cit-auth-after",
    "side": "after",
    "path": AUTH_FILE["path"],
    "version_id": VERS_V3["id"],
    "start_line": 1,
    "end_line": 4,
    "content": AUTH_CODE,
}
CITATION_FILTER_V2 = {
    "id": "cit-filter-v2",
    "side": "after",
    "path": FILTER_FILE["path"],
    "version_id": VERS_V2["id"],
    "start_line": 1,
    "end_line": 2,
    "content": FILTER_CODE_V2,
}

QUIZ_Q1 = {
    "id": "quiz-q1",
    "version_id": VERS_V3["id"],
    "category": "explain",
    "difficulty": "easy",
    "prompt": "What does active_items return when items contains inactive entries?",
    "choices": [
        {"id": "a", "label": "Only items with a truthy active flag"},
        {"id": "b", "label": "Every item unchanged"},
    ],
    "hint_count": 1,
    "evidence": [
        {
            "path": FILTER_FILE["path"],
            "start_line": 2,
            "end_line": 4,
            "explanation": "List comprehension checks item.get('active').",
        }
    ],
    "concept_ids": ["functions"],
}
QUIZ_Q2 = {
    "id": "quiz-q2",
    "version_id": VERS_V3["id"],
    "category": "predict",
    "difficulty": "easy",
    "prompt": "What does is_authorized(None) return?",
    "choices": [
        {"id": "a", "label": "False"},
        {"id": "b", "label": "True"},
    ],
    "hint_count": 1,
    "evidence": [
        {
            "path": AUTH_FILE["path"],
            "start_line": 1,
            "end_line": 3,
            "explanation": "Early guard returns False when user is None.",
        }
    ],
    "concept_ids": ["functions"],
}


def _assert_fits_viewport(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (
        "Horizontal overflow detected"
    )


def _file_payload(meta, text):
    total = len(text.splitlines())
    return {
        **meta,
        "text": text,
        "start_line": 1,
        "end_line": total,
        "total_lines": total,
    }


def _development_v2_to_v3():
    return {
        "baseline_id": VERS_V2["id"],
        "target_id": VERS_V3["id"],
        "state": "changes",
        "groups": [
            {
                "id": "g-filter",
                "title": "Filter active items",
                "kind": "modified",
                "paths": {FILTER_FILE["path"]: "modified"},
                "symbols": {"function": [["sym_active", "active_items"]]},
                "routes": {},
                "dependency_changes": 0,
                "capabilities": [],
                "concepts": [
                    {
                        "id": "functions",
                        "name": "Functions",
                        "evidence_id": CITATION_FILTER_AFTER["id"],
                        "line": 2,
                    }
                ],
                "diffs": {},
                "evidence": [CITATION_FILTER_AFTER, CITATION_FILTER_BEFORE],
                "limitations": [],
            },
            {
                "id": "g-tests",
                "title": "Filter unit tests",
                "kind": "tests",
                "paths": {TEST_FILE["path"]: "added"},
                "symbols": {"function": [["sym_test", "test_active_items"]]},
                "routes": {},
                "dependency_changes": 0,
                "capabilities": [],
                "concepts": [],
                "diffs": {},
                "evidence": [CITATION_TEST_AFTER],
                "limitations": [],
            },
        ],
        "stale_walkthroughs": [],
        "limitations": ["Dynamic call targets are omitted."],
        "generation": {
            "status": "ok",
            "cache_hit": True,
            "annotations": {
                "g-filter": {
                    "what_changed": "active_items now keeps items where active is truthy.",
                    "before": "Returned inactive items.",
                    "after": "Returns active items and guards empty input.",
                    "implementation": "Added empty guard and removed negation.",
                    "significance": "Fixes inverted filtering behavior.",
                    "uncertainty": "",
                    "before_ids": [CITATION_FILTER_BEFORE["id"]],
                    "after_ids": [CITATION_FILTER_AFTER["id"]],
                }
            },
            "limitations": [],
        },
    }


def _development_v1_to_v3():
    return {
        "baseline_id": VERS_V1["id"],
        "target_id": VERS_V3["id"],
        "state": "changes",
        "groups": [
            {
                "id": "g-v1-v3",
                "title": "Initial auth and filter rollout",
                "kind": "new",
                "paths": {AUTH_FILE["path"]: "added"},
                "symbols": {"function": [["sym_auth", "is_authorized"]]},
                "routes": {},
                "dependency_changes": 0,
                "capabilities": [],
                "concepts": [],
                "diffs": {},
                "evidence": [CITATION_AUTH_AFTER],
                "limitations": [],
            }
        ],
        "stale_walkthroughs": [],
        "limitations": [],
        "generation": {
            "status": "unavailable",
            "cache_hit": False,
            "annotations": {},
            "limitations": [],
        },
    }


def _development_v1_to_v2():
    return {
        "baseline_id": VERS_V1["id"],
        "target_id": VERS_V2["id"],
        "state": "changes",
        "groups": [
            {
                "id": "g-v1-v2",
                "title": "Baseline filter guard",
                "kind": "modified",
                "paths": {FILTER_FILE["path"]: "modified"},
                "symbols": {"function": [["sym_active", "active_items"]]},
                "routes": {},
                "dependency_changes": 0,
                "capabilities": [],
                "concepts": [],
                "diffs": {},
                "evidence": [CITATION_FILTER_V2],
                "limitations": [],
            }
        ],
        "stale_walkthroughs": [],
        "limitations": [],
        "generation": {
            "status": "unavailable",
            "cache_hit": False,
            "annotations": {},
            "limitations": [],
        },
    }


def _development_first_use(target_id):
    return {
        "baseline_id": None,
        "target_id": target_id,
        "state": "first_use",
        "groups": [],
        "stale_walkthroughs": [],
        "limitations": [],
        "generation": {
            "status": "not_requested",
            "cache_hit": False,
            "annotations": {},
            "limitations": [],
        },
    }


def _common_version_fixtures(version_id):
    base = f"{REPO_ROOT}/versions/{version_id}"
    filter_code = FILTER_CODE_V2 if version_id == VERS_V2["id"] else FILTER_CODE_V3
    files = {
        FILTER_FILE["path"]: (FILTER_FILE, filter_code),
        AUTH_FILE["path"]: (AUTH_FILE, AUTH_CODE),
        TEST_FILE["path"]: (TEST_FILE, TEST_CODE),
    }
    routes = {
        base + "/learning": {
            "states": {},
            "reviews": [],
            "attempts": [],
            "recent": [],
        },
        base + "/concepts": {
            "concepts": [
                {
                    "id": "functions",
                    "name": "Functions",
                    "description": "Write and call a Python function.",
                    "category": "Programming",
                    "aliases": [],
                    "prerequisites": [],
                    "evidence": [
                        {
                            "path": FILTER_FILE["path"],
                            "start_line": 2,
                            "end_line": 4,
                            "explanation": "active_items filters input records.",
                        }
                    ],
                }
            ],
            "truncated": False,
        },
        base + "/curriculum": {"tracks": [], "project_sections": []},
        base + "/curriculum/project": {
            "project": {"purpose": None, "documented_journey": None, "limitations": []},
            "features": [],
            "architecture": {
                "provenance": "source_derived",
                "validation_status": "partial",
                "components": [],
                "relationships": [],
                "limitations": [],
            },
            "facts": [],
            "evidence": [],
            "limitations": [],
            "status": "deterministic",
        },
        base + "/knowledge-map": {"nodes": []},
        base + "/mastery-evidence": {"items": []},
        base + "/intelligence/capability-map": {
            "entries": {k: [] for k in ("screen", "api", "worker", "command", "function")},
        },
        base + "/visual-decisions": {"examples": []},
        base + "/history": {
            "revisions": [
                {
                    "sha": VERS_V3["commit_sha"],
                    "title": "Fix active item filter",
                    "date": VERS_V3["published_at"],
                }
            ]
        },
    }
    for meta, text in files.values():
        routes[base + "/files/" + meta["id"]] = _file_payload(meta, text)
    return routes, files


def verify(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    served_assessments = set()
    submitted_attempts = []
    hint_requests = []
    assessment_requests = []
    development_requests = []

    fixtures = {
        "/api/v1/repositories": [
            {
                "id": REPO_ID,
                "name": "Fixture",
                "source_kind": "github",
                "source_key": "test/fixture",
                "latest_version": VERS_V3,
            }
        ],
        f"{REPO_ROOT}/versions": SNAPSHOTS,
        "/api/v1/experience/settings": {"source_sharing": False},
        "/api/v1/progress": {"items": []},
        "/api/v1/reviews": {"items": []},
    }
    files_by_version = {}
    for snap in SNAPSHOTS:
        ver_routes, ver_files = _common_version_fixtures(snap["id"])
        fixtures.update(ver_routes)
        files_by_version[snap["id"]] = ver_files

    def replay(route):
        request = route.request
        if not request.url.startswith(url + "/"):
            return route.abort()
        parsed = urlsplit(request.url)
        path = parsed.path
        if not path.startswith("/api/"):
            return route.continue_()

        method = request.method.upper()
        query = parse_qs(parsed.query)

        # Multi-question quiz generation with partial availability.
        if path == "/api/v1/assessments" and method == "POST":
            body = json.loads(request.post_data or "{}")
            category = body.get("category")
            assessment_requests.append(body)
            if category == "explain" and QUIZ_Q1["id"] not in served_assessments:
                served_assessments.add(QUIZ_Q1["id"])
                return route.fulfill(json=QUIZ_Q1)
            if category == "predict" and QUIZ_Q2["id"] not in served_assessments:
                served_assessments.add(QUIZ_Q2["id"])
                return route.fulfill(json=QUIZ_Q2)
            return route.fulfill(
                status=422,
                json={"detail": f"No matching source pattern for {category}"},
            )

        if path == f"/api/v1/assessments/{QUIZ_Q1['id']}/hints" and method == "POST":
            hint_requests.append(QUIZ_Q1["id"])
            return route.fulfill(
                json={
                    "hint": "Check whether the guard keeps matching items.",
                    "index": 1,
                    "remaining": 0,
                }
            )

        if path == f"/api/v1/assessments/{QUIZ_Q1['id']}/attempts" and method == "POST":
            body = json.loads(request.post_data or "{}")
            assert body.get("idempotency_key"), "Attempt request must include idempotency_key"
            submitted_attempts.append(body)
            correct = body.get("answer") == "a"
            return route.fulfill(
                json={
                    "attempt_id": "attempt-q1",
                    "assessment_id": QUIZ_Q1["id"],
                    "correct": correct,
                    "score": 1 if correct else 0,
                    "feedback": "Correctly identified that active_items keeps truthy active entries.",
                    "expected_answer": "Only items with a truthy active flag",
                    "method": "deterministic",
                    "evidence": QUIZ_Q1["evidence"],
                    "rubric": [{"criterion": "Explains filter predicate", "met": correct}],
                    "hints_used": len(hint_requests),
                    "related_concept_ids": ["functions"],
                }
            )

        # Learn from Changes deterministic comparisons by (target, baseline).
        prefix = f"{REPO_ROOT}/versions/"
        if path.startswith(prefix) and path.endswith("/development"):
            target_id = path[len(prefix) : -len("/development")]
            baseline_id = query.get("baseline", [""])[0]
            development_requests.append((target_id, baseline_id))
            if target_id == VERS_V3["id"] and baseline_id in ("", VERS_V2["id"]):
                return route.fulfill(json=_development_v2_to_v3())
            if target_id == VERS_V3["id"] and baseline_id == VERS_V1["id"]:
                return route.fulfill(json=_development_v1_to_v3())
            if target_id == VERS_V2["id"] and baseline_id in ("", VERS_V1["id"]):
                return route.fulfill(json=_development_v1_to_v2())
            return route.fulfill(json=_development_first_use(target_id))

        if path.startswith(prefix) and path.endswith("/file-at"):
            version_id = path[len(prefix) : -len("/file-at")]
            req_path = query.get("path", [FILTER_FILE["path"]])[0]
            ver_files = files_by_version.get(version_id, files_by_version[VERS_V3["id"]])
            meta, _ = ver_files.get(req_path, (FILTER_FILE, FILTER_CODE_V3))
            return route.fulfill(json=meta)

        if path == "/api/v1/progress" and submitted_attempts:
            return route.fulfill(
                json={
                    "items": [
                        {
                            "attempt_id": "attempt-q1",
                            "category": "explain",
                            "prompt": QUIZ_Q1["prompt"],
                            "correct": True,
                            "created_at": "2026-12-21T00:05:00Z",
                        }
                    ]
                }
            )

        if path in fixtures:
            return route.fulfill(json=fixtures[path])

        return route.fulfill(status=404, json={"message": f"No fixture for {path}"})

    page.route("**/*", replay)
    page.goto(url + "/?tab=Knowledge", wait_until="domcontentloaded")

    # Keep a draft on the earlier revision before returning to the latest one.
    page.locator("details.fg-worktree > summary").click()
    page.get_by_label("View snapshot").select_option(VERS_V2["id"])
    if width < 900:
        page.get_by_role("button", name="Menu", exact=True).click()
    page.get_by_role("navigation", name="Project navigation").get_by_role(
        "button", name="Ask", exact=True
    ).click()
    page.get_by_role("textbox", name="Ask a question about this repository").fill(
        "Keep this earlier revision draft"
    )
    page.get_by_label("View snapshot").select_option("")
    if width < 900:
        page.get_by_role("button", name="Menu", exact=True).click()
    page.get_by_role("navigation", name="Project navigation").get_by_role(
        "button", name="Learn", exact=True
    ).click()

    # Verify Learn mode tabs are visible and switch to Practice.
    learn_nav = page.get_by_role("navigation", name="Learning sections")
    expect(learn_nav.get_by_role("button", name="Learning path")).to_be_visible()
    expect(learn_nav.get_by_role("button", name="Learn from changes")).to_be_visible()
    expect(learn_nav.get_by_role("button", name="Practice")).to_be_visible()

    learn_nav.get_by_role("button", name="Practice").click()
    quiz_toggle = page.locator("details > summary", has_text="Start a multi-question quiz")
    expect(quiz_toggle).to_be_visible()
    quiz_toggle.click()

    quiz = page.locator("section.learn-quiz")
    expect(quiz.get_by_role("heading", name="Multi-question quiz")).to_be_visible()

    # Request 4 mixed questions; only 2 succeed and 2 categories return 422.
    quiz.get_by_label("Questions").select_option("4")
    quiz.get_by_label("Category").select_option("mixed")
    quiz.get_by_role("button", name="Start quiz").click()

    partial_banner = quiz.locator('.learn-quiz-banner[data-tone="partial"]')
    expect(partial_banner).to_contain_text(
        "Partial quiz: prepared 2 of 4 requested questions."
    )
    expect(partial_banner).to_contain_text("Find a mistake")
    expect(partial_banner).to_contain_text("Compare approaches")
    expect(quiz.get_by_role("button", name="Summary (0/2)")).to_be_visible()
    expect(quiz.get_by_text(QUIZ_Q1["prompt"])).to_be_visible()

    # Request a hint on Question 1.
    hint_btn = quiz.get_by_role("button", name="Show hint (1 left)")
    expect(hint_btn).to_be_visible()
    hint_btn.click()
    expect(
        quiz.get_by_text("Hint 1: Check whether the guard keeps matching items.", exact=False)
    ).to_be_visible()
    expect(quiz.get_by_role("button", name="No more hints")).to_be_disabled()

    # Open source evidence from Question 1 and close the drawer cleanly.
    quiz_cite = quiz.get_by_role("button", name="src/filter.py:2–4", exact=True)
    expect(quiz_cite).to_be_visible()
    quiz_cite.click()
    expect(page.get_by_text("def active_items(items):", exact=True)).to_be_visible()
    page.keyboard.press("Escape")

    # Answer Question 1 only; leave Question 2 unanswered.
    quiz.get_by_label("Only items with a truthy active flag").check()
    quiz.get_by_role("button", name="Submit answer").click()
    expect(quiz.get_by_text("Correct · Score: 1 / 1")).to_be_visible()
    expect(quiz.get_by_text("Hints used: 1", exact=False)).to_be_visible()

    # Move to Question 2 and confirm it is unanswered before checking Summary.
    quiz.get_by_role("button", name="Next question").click()
    expect(quiz.get_by_text(QUIZ_Q2["prompt"])).to_be_visible()
    expect(quiz.get_by_role("button", name="Summary (1/2)")).to_be_visible()

    # Summary must score only the 1 answered question (1 / 1, 100%), not 1/2 or 1/4.
    quiz.get_by_role("button", name="Summary (1/2)").click()
    summary = quiz.get_by_role("region", name="Quiz summary")
    expect(summary).to_be_visible()
    expect(summary.locator("dt", has_text="Graded score").locator("..").locator("dd")).to_have_text(
        "1 / 1"
    )
    expect(
        summary.locator("dt", has_text="Accuracy (answered)").locator("..").locator("dd")
    ).to_have_text("100%")
    expect(
        summary.locator("dt", has_text="Questions answered").locator("..").locator("dd")
    ).to_have_text("1 / 2")
    expect(
        summary.get_by_text("1 question is still unanswered.", exact=False)
    ).to_be_visible()
    expect(summary.get_by_text("Not submitted yet — no score recorded.")).to_be_visible()
    _assert_fits_viewport(page)

    # Switch to Learn from changes tab.
    learn_nav.get_by_role("button", name="Learn from changes").click()
    changes = page.locator("section.learn-changes")
    expect(
        changes.get_by_role("heading", name="Study what changed in this project")
    ).to_be_visible()
    expect(changes.get_by_role("heading", name="Filter active items")).to_be_visible()
    expect(changes.get_by_role("heading", name="Filter unit tests")).to_be_visible()

    # Verify filter toggle within Learn from changes.
    changes.get_by_role("button", name="Tests & support (1)").click()
    expect(changes.get_by_role("heading", name="Filter unit tests")).to_be_visible()
    expect(changes.get_by_role("heading", name="Filter active items")).to_have_count(0)
    changes.get_by_role("button", name="All changes (2)").click()
    expect(changes.get_by_role("heading", name="Filter active items")).to_be_visible()

    # Open source evidence citation inside Learn from changes.
    changes_cite = changes.locator("button.learn-changes-link-btn", has_text="filter.py:2").first
    expect(changes_cite).to_be_visible()
    changes_cite.click()
    expect(page.get_by_text("item.get('active')", exact=False)).to_be_visible()
    page.keyboard.press("Escape")

    # Verify snapshot selectors prevent self-comparison and load new comparisons.
    baseline_select = changes.get_by_label("Baseline snapshot")
    target_select = changes.get_by_label("Target snapshot")
    expect(baseline_select.locator(f'option[value="{VERS_V3["id"]}"]')).to_be_disabled()

    baseline_select.select_option(VERS_V1["id"])
    expect(
        changes.get_by_role("heading", name="Initial auth and filter rollout")
    ).to_be_visible()
    expect(changes.locator("button.learn-changes-link-btn", has_text="auth.py:1")).to_be_visible()

    target_select.select_option(VERS_V2["id"])
    expect(changes.get_by_role("heading", name="Baseline filter guard")).to_be_visible()
    _assert_fits_viewport(page)

    # Verify switching Learn sub-tabs back and forth cleanly.
    learn_nav.get_by_role("button", name="Learning path").click()
    expect(changes).to_have_count(0)
    learn_nav.get_by_role("button", name="Practice").click()
    expect(page.locator("details > summary", has_text="Start a multi-question quiz")).to_be_visible()
    learn_nav.get_by_role("button", name="Learn from changes").click()
    expect(
        changes.get_by_role("heading", name="Study what changed in this project")
    ).to_be_visible()

    _assert_fits_viewport(page)
    assert len(hint_requests) == 1, f"Expected 1 hint request, got {hint_requests}"
    assert len(submitted_attempts) == 1, f"Expected 1 submitted attempt, got {submitted_attempts}"
    assert (VERS_V3["id"], VERS_V1["id"]) in development_requests
    assert (VERS_V2["id"], "") in development_requests or (
        VERS_V2["id"],
        VERS_V1["id"],
    ) in development_requests

    # A before-source question must switch to that source's own revision.
    target_select = changes.get_by_label("Target snapshot")
    target_select.select_option(VERS_V3["id"])
    baseline_select = changes.get_by_label("Baseline snapshot")
    baseline_select.select_option(VERS_V2["id"])
    card = changes.locator(".learn-changes-card").filter(
        has=page.get_by_role("heading", name="Filter active items")
    )
    card.get_by_role("button", name="Ask about before source").click()
    prompt = page.get_by_role("textbox", name="Ask a question about this repository")
    expect(prompt).to_have_value("Keep this earlier revision draft")
    expect(page.get_by_text(
        "Explain the before source for Filter active items in this snapshot. What can it establish?",
        exact=True,
    )).to_be_visible()
    page.get_by_role("button", name="Replace draft with lesson question").click()
    expect(prompt).to_have_value(
        "Explain the before source for Filter active items in this snapshot. What can it establish?"
    )
    expect(page.get_by_text("src/filter.py", exact=False).first).to_be_visible()
    expect(page.get_by_text("2222222222", exact=True)).to_be_visible()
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
    print("Learning quiz and Learn from Changes browser checks passed on phone and desktop.")
