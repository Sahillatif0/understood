"""Offline Playwright integration test for AST execution_fact practice in Learn lessons."""

import argparse
import json
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from v45_workspace_citation_browser import BASE, VERS

FILTER_FILE = {
    "id": "filter-file",
    "path": "src/filters.py",
    "language": "python",
}
FILTER_TEXT = "\n".join(
    [
        "def active_items(items):",
        '    return [item for item in items if item["active"]]',
    ]
)

SUM_FILE = {
    "id": "sum-file",
    "path": "src/totals.py",
    "language": "python",
}
SUM_TEXT = "\n".join(
    [
        "def total_score(scores):",
        "    return sum(scores, 10)",
    ]
)

COMP_EVIDENCE = {
    "id": "ev-comp-1",
    "path": FILTER_FILE["path"],
    "start_line": 2,
    "end_line": 2,
    "observation": "Filters items by active flag.",
    "content": FILTER_TEXT.splitlines()[1],
}

SUM_EVIDENCE = {
    "id": "ev-sum-1",
    "path": SUM_FILE["path"],
    "start_line": 2,
    "end_line": 2,
    "observation": "Sums scores starting from 10.",
    "content": SUM_TEXT.splitlines()[1],
}

COMP_FACT = {
    "kind": "comprehension_filter",
    "language": "python",
    "concept_id": "comprehensions",
    "path": FILTER_FILE["path"],
    "start_line": 2,
    "end_line": 2,
    "expression": '[item for item in items if item["active"]]',
    "enclosing_scope": "active_items",
    "evidence_id": "ev-comp-1",
    "assumptions": [
        {
            "id": "pure_iterable",
            "description": "Assumes 'items' is an iterable producing values without side effects.",
        },
        {
            "id": "no_side_effects",
            "description": "Static AST fact only; does not execute repository code or verify runtime types or exceptions.",
        },
    ],
    "data": {
        "collection": "items",
        "target": "item",
        "output_expression": "item",
        "output_access": {"kind": "name"},
        "predicate_expression": 'item["active"]',
        "predicate_kind": "subscript",
        "access": {"kind": "subscript", "key": "active"},
        "negated": False,
        "operator": None,
        "literal_value": None,
    },
}

SUM_FACT = {
    "kind": "sum_return",
    "language": "python",
    "concept_id": "functions",
    "path": SUM_FILE["path"],
    "start_line": 2,
    "end_line": 2,
    "expression": "return sum(scores, 10)",
    "enclosing_scope": "total_score",
    "evidence_id": "ev-sum-1",
    "assumptions": [
        {
            "id": "builtin_sum",
            "description": "Assumes 'sum' refers to Python's built-in sum() function and is not shadowed at runtime.",
        },
        {
            "id": "no_side_effects",
            "description": "Static AST fact only; does not execute repository code or verify runtime types or exceptions.",
        },
    ],
    "data": {
        "function_name": "total_score",
        "parameters": ["scores"],
        "argument_expression": "scores",
        "start_value": 10,
        "iterable": "scores",
        "target": None,
        "value_expression": "scores",
        "predicate_expression": None,
        "access": {"kind": "name"},
    },
}

UNSUPPORTED_FACT = {
    **COMP_FACT,
    "kind": "regex_match",
}

MALFORMED_SUM_FACT = {
    **SUM_FACT,
    "data": {
        **SUM_FACT["data"],
        "target": "x",
        "predicate_expression": "x > 0",
    },
}

MEMBERSHIP_FACT = {
    "kind": "membership_return",
    "language": "python",
    "concept_id": "functions",
    "path": SUM_FILE["path"],
    "start_line": 2,
    "end_line": 2,
    "expression": 'return role in ("admin", "owner")',
    "enclosing_scope": "is_privileged",
    "evidence_id": "ev-sum-1",
    "assumptions": [
        {
            "id": "standard_equality",
            "description": "Assumes 'role' uses standard Python equality and hashing.",
        },
        {
            "id": "no_side_effects",
            "description": "Static AST fact only; does not execute repository code or verify runtime types or exceptions.",
        },
    ],
    "data": {
        "function_name": "is_privileged",
        "parameters": ["role"],
        "target": "role",
        "operator": "in",
        "negated": False,
        "container_kind": "tuple",
        "values": ["admin", "owner"],
    },
}

TERNARY_FACT = {
    "kind": "ternary_return",
    "language": "python",
    "concept_id": "functions",
    "path": SUM_FILE["path"],
    "start_line": 2,
    "end_line": 2,
    "expression": 'return "on" if active else "off"',
    "enclosing_scope": "status_label",
    "evidence_id": "ev-sum-1",
    "assumptions": [
        {
            "id": "standard_truthiness",
            "description": "Assumes 'active' uses standard Python truthiness.",
        },
        {
            "id": "no_side_effects",
            "description": "Static AST fact only; does not execute repository code or verify runtime types or exceptions.",
        },
    ],
    "data": {
        "function_name": "status_label",
        "parameters": ["active"],
        "condition": "active",
        "negated": False,
        "true_value": "on",
        "false_value": "off",
    },
}

LEN_FACT = {
    "kind": "len_return",
    "language": "python",
    "concept_id": "functions",
    "path": SUM_FILE["path"],
    "start_line": 2,
    "end_line": 2,
    "expression": "return len(items)",
    "enclosing_scope": "count_items",
    "evidence_id": "ev-sum-1",
    "assumptions": [
        {
            "id": "builtin_len",
            "description": "Assumes 'len' refers to built-in len().",
        },
        {
            "id": "no_side_effects",
            "description": "Static AST fact only; does not execute repository code or verify runtime types or custom __len__ methods.",
        },
    ],
    "data": {
        "function_name": "count_items",
        "parameters": ["items"],
        "target": "items",
    },
}


def _file_payload(meta, text):
    total = len(text.splitlines())
    return {
        **meta,
        "text": text,
        "start_line": 1,
        "end_line": total,
        "total_lines": total,
    }


def _lesson(concept_id, name, description, evidence, execution_fact, related):
    return {
        "concept": {
            "id": concept_id,
            "name": name,
            "description": description,
            "aliases": [],
        },
        "evidence": [evidence],
        "outline": {
            "definition": description,
            "explanation": "General concept guidance.",
            "why": "A general reason to use the concept.",
            "example": "A hypothetical example.",
            "misconceptions": ["A common misconception."],
            "tradeoffs": ["A general trade-off."],
            "observation": evidence["observation"],
            "evidence_id": evidence["id"],
            "walkthrough": ["Inspect the excerpt."],
            "alternatives": [],
            "limitation": "The excerpt may not show the whole behavior.",
        },
        "generation": {
            "status": "unavailable",
            "cached": False,
            "message": None,
            "data": None,
        },
        "exercise": {
            "id": f"ex-{concept_id}",
            "prompt": f"Explain how {name} works here.",
            "hint": "Look at the cited expression.",
        },
        "execution_fact": execution_fact,
        "capabilities": [],
        "changed_paths": [],
        "projects": [],
        "related": related,
        "saved_walkthrough": None,
    }


def _assert_responsive_and_accessible(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (
        "Horizontal overflow detected"
    )
    targets = page.evaluate(
        """() => {
            const els = Array.from(document.querySelectorAll('.fg-fact-radio, .fg-fact-controls button'));
            return els.map(e => ({ text: e.textContent.trim(), height: e.getBoundingClientRect().height }));
        }"""
    )
    assert all(item["height"] >= 44 for item in targets), targets


def verify(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 844})
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    mode = {"comp": "valid", "functions": "valid"}

    topics = [
        {
            "id": "comprehensions",
            "name": "Comprehensions",
            "description": "Filter collections concisely.",
            "category": "Programming",
            "aliases": [],
            "prerequisites": [],
            "evidence": [
                {
                    "id": COMP_EVIDENCE["id"],
                    "path": FILTER_FILE["path"],
                    "start_line": 2,
                    "end_line": 2,
                }
            ],
        },
        {
            "id": "functions",
            "name": "Functions",
            "description": "Return computed values.",
            "category": "Programming",
            "aliases": [],
            "prerequisites": [],
            "evidence": [
                {
                    "id": SUM_EVIDENCE["id"],
                    "path": SUM_FILE["path"],
                    "start_line": 2,
                    "end_line": 2,
                }
            ],
        },
    ]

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
            "states": {"comprehensions": "explored", "functions": "explored"},
            "reviews": [],
            "attempts": [],
            "recent": [
                {"id": "comprehensions", "name": "Comprehensions"},
                {"id": "functions", "name": "Functions"},
            ],
        },
        BASE + "/learning/comprehensions/activity": {
            "states": {"comprehensions": "explored", "functions": "explored"},
            "reviews": [],
            "attempts": [],
            "recent": [{"id": "comprehensions", "name": "Comprehensions"}],
        },
        BASE + "/learning/functions/activity": {
            "states": {"comprehensions": "explored", "functions": "explored"},
            "reviews": [],
            "attempts": [],
            "recent": [{"id": "functions", "name": "Functions"}],
        },
        BASE + "/concepts": {"concepts": topics},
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
        BASE + "/files/" + FILTER_FILE["id"]: _file_payload(FILTER_FILE, FILTER_TEXT),
        BASE + "/files/" + SUM_FILE["id"]: _file_payload(SUM_FILE, SUM_TEXT),
        "/api/v1/progress": {"items": []},
        "/api/v1/reviews": {"items": []},
    }

    def replay(route):
        request = route.request
        if not request.url.startswith(url + "/"):
            return route.abort()
        parsed = urlsplit(request.url)
        path = parsed.path
        if not path.startswith("/api/"):
            return route.continue_()

        if path == BASE + "/file-at":
            req_path = parse_qs(parsed.query).get("path", [""])[0]
            if req_path == SUM_FILE["path"]:
                return route.fulfill(json=SUM_FILE)
            return route.fulfill(json=FILTER_FILE)

        if path == BASE + "/learning/comprehensions":
            fact = COMP_FACT if mode["comp"] == "valid" else UNSUPPORTED_FACT
            return route.fulfill(
                json=_lesson(
                    "comprehensions",
                    "Comprehensions",
                    "Filter collections concisely.",
                    COMP_EVIDENCE,
                    fact,
                    [
                        {
                            "id": "functions",
                            "name": "Functions",
                            "prerequisite": False,
                            "indexed": True,
                        }
                    ],
                )
            )

        if path == BASE + "/learning/functions":
            fact_map = {
                "valid": SUM_FACT,
                "membership": MEMBERSHIP_FACT,
                "ternary": TERNARY_FACT,
                "malformed": MALFORMED_SUM_FACT,
            }
            fact = fact_map[mode["functions"]]
            return route.fulfill(
                json=_lesson(
                    "functions",
                    "Functions",
                    "Return computed values.",
                    SUM_EVIDENCE,
                    fact,
                    [
                        {
                            "id": "comprehensions",
                            "name": "Comprehensions",
                            "prerequisite": False,
                            "indexed": True,
                            "relationship": "next_topic",
                            "state": "demonstrated",
                        },
                        {
                            "id": "expressions",
                            "name": "Expressions",
                            "prerequisite": True,
                            "indexed": False,
                            "relationship": "prerequisite",
                            "state": "not_started",
                        },
                    ],
                )
            )

        if path in fixtures:
            return route.fulfill(json=fixtures[path])
        return route.fulfill(status=404, json={"message": f"No fixture: {path}"})

    page.route("**/*", replay)

    # 1. Valid comprehension_filter lesson
    page.goto(url + "/?tab=Knowledge", wait_until="domcontentloaded")
    page.get_by_role("button", name="Concepts", exact=True).click()
    page.get_by_role("button", name="Comprehensions", exact=True).first.click()
    expect(
        page.get_by_role("heading", name="Comprehensions", exact=True)
    ).to_be_visible()

    practice = page.locator("section.fg-fact-practice")
    expect(practice).to_be_visible()
    expect(practice).to_have_attribute("data-fact-kind", "comprehension_filter")
    expect(practice.get_by_text("src/filters.py:2")).to_be_visible()
    expect(practice.locator(".fg-fact-assumptions")).to_have_attribute("open", "")
    outline = page.get_by_role("region", name="Source walkthrough")
    expect(outline.get_by_role("heading", name="Common misconceptions")).to_be_visible()
    expect(outline.get_by_text("A common misconception.")).to_be_visible()
    expect(outline.get_by_role("heading", name="Trade-offs")).to_be_visible()
    expect(outline.get_by_text("A general trade-off.")).to_be_visible()
    expect(outline.get_by_text("The indexed observation links", exact=False)).to_be_visible()
    expect(
        practice.get_by_text("never executes repository code", exact=False)
    ).to_be_visible()
    # Generic static MembershipPrediction is replaced when execution_fact is active.
    expect(page.get_by_role("heading", name="Predict the result")).to_have_count(0)
    related_region = page.get_by_role("region", name="Related concepts")
    expect(related_region.get_by_role("heading", name="Other indexed topics")).to_be_visible()
    expect(related_region.get_by_role("button", name="Functions", exact=True)).to_be_visible()
    _assert_responsive_and_accessible(page)

    # Incorrect prediction feedback
    practice.get_by_role("radio", name="Filtered out").check()
    feedback = practice.locator(".fg-fact-feedback")
    expect(feedback).to_have_attribute("data-correct", "false")
    expect(feedback.get_by_text("Not quite.", exact=False)).to_be_visible()
    expect(feedback.get_by_text("Expected:", exact=False)).to_be_visible()
    expect(feedback.get_by_role("list", name="Step-by-step evaluation")).to_be_visible()

    # Correct prediction feedback
    practice.get_by_role("radio", name='Included ({"active": True})').check()
    expect(feedback).to_have_attribute("data-correct", "true")
    expect(feedback.get_by_text("Correct.", exact=False)).to_be_visible()

    # Hint toggle
    hint_btn = practice.get_by_role("button", name="Show hint")
    hint_btn.click()
    expect(practice.get_by_role("button", name="Hide hint")).to_be_visible()

    # Clicking source citation opens the file preview
    practice.get_by_role("button", name="src/filters.py:2").click()
    expect(page.get_by_text("def active_items(items):", exact=False)).to_be_visible()
    page.keyboard.press("Escape")

    # 2. Changing lesson depth resets exercise state
    page.get_by_label("Lesson depth").select_option("technical")
    expect(practice).to_be_visible()
    expect(practice.get_by_role("button", name="Show hint")).to_be_visible()
    expect(practice.locator(".fg-fact-feedback")).to_be_empty()

    # 3. Changing focus/lesson to sum_return resets and renders sum practice
    page.get_by_role("complementary", name="Concept atlas").get_by_role("button", name="Functions", exact=True).click()
    expect(
        page.get_by_role("heading", name="Functions", exact=True)
    ).to_be_visible()
    expect(practice).to_have_attribute("data-fact-kind", "sum_return")
    expect(practice.get_by_text("src/totals.py:2")).to_be_visible()
    expect(practice.get_by_text("Start value:", exact=False)).to_be_visible()
    expect(practice.locator(".fg-fact-assumptions")).to_have_attribute("open", "")
    fn_related = page.get_by_role("region", name="Related concepts")
    expect(fn_related.get_by_role("heading", name="Prerequisites")).to_be_visible()
    expect(fn_related.get_by_text("Expressions · prerequisite (not indexed)")).to_be_visible()
    expect(fn_related.get_by_role("heading", name="Recommended next")).to_be_visible()
    expect(fn_related.get_by_role("button", name="Comprehensions", exact=True)).to_be_visible()
    expect(fn_related.get_by_text("demonstrated in prior exercise")).to_be_visible()
    _assert_responsive_and_accessible(page)

    # Empty iterable returns start_value (10)
    practice.get_by_role("radio", name="Empty iterable").check()
    practice.get_by_role("radio", name="11", exact=True).check()
    expect(practice.locator(".fg-fact-feedback")).to_have_attribute("data-correct", "false")
    practice.get_by_role("radio", name="10", exact=True).check()
    expect(practice.locator(".fg-fact-feedback")).to_have_attribute("data-correct", "true")

    # 4. Unsupported/malformed facts fail closed safely
    mode["comp"] = "unsupported"
    mode["functions"] = "malformed"

    page.get_by_role("complementary", name="Concept atlas").get_by_role("button", name="Comprehensions", exact=True).click()
    expect(
        page.get_by_role("heading", name="Comprehensions", exact=True)
    ).to_be_visible()
    # Switch depth so a fresh fetch hits the unsupported mock (staleTime is Infinity per key)
    page.get_by_label("Lesson depth").select_option("detailed")
    expect(page.locator("section.fg-fact-practice")).to_have_count(0)
    expect(page.get_by_role("heading", name="Predict the result")).to_be_visible()

    page.get_by_role("complementary", name="Concept atlas").get_by_role("button", name="Functions", exact=True).click()
    expect(
        page.get_by_role("heading", name="Functions", exact=True)
    ).to_be_visible()
    page.get_by_label("Lesson depth").select_option("simple")
    expect(page.locator("section.fg-fact-practice")).to_have_count(0)

    assert not errors, errors
    page.close()


def verify_reflection_hints(browser, url, width):
    def _setup_page(block_storage=False):
        page = browser.new_page(viewport={"width": width, "height": 844})
        page.set_default_timeout(10000)
        errors = []
        submissions = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        if block_storage:
            page.add_init_script(
                """(() => {
                    const fail = () => { throw new DOMException('blocked', 'SecurityError'); };
                    Storage.prototype.getItem = fail;
                    Storage.prototype.setItem = fail;
                    Storage.prototype.removeItem = fail;
                })()"""
            )
        topics = [
            {
                "id": "comprehensions",
                "name": "Comprehensions",
                "description": "Filter collections concisely.",
                "category": "Programming",
                "aliases": [],
                "prerequisites": [],
                "evidence": [
                    {
                        "id": COMP_EVIDENCE["id"],
                        "path": FILTER_FILE["path"],
                        "start_line": 2,
                        "end_line": 2,
                    }
                ],
            },
        ]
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
                "states": {"comprehensions": "explored"},
                "reviews": [],
                "attempts": [],
                "recent": [{"id": "comprehensions", "name": "Comprehensions"}],
            },
            BASE + "/learning/comprehensions/activity": {
                "states": {"comprehensions": "explored"},
                "reviews": [],
                "attempts": [],
                "recent": [{"id": "comprehensions", "name": "Comprehensions"}],
            },
            BASE + "/concepts": {"concepts": topics},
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
            BASE + "/files/" + FILTER_FILE["id"]: _file_payload(FILTER_FILE, FILTER_TEXT),
            "/api/v1/progress": {"items": []},
            "/api/v1/reviews": {"items": []},
        }

        def replay(route):
            request = route.request
            if not request.url.startswith(url + "/"):
                return route.abort()
            parsed = urlsplit(request.url)
            path = parsed.path
            if not path.startswith("/api/"):
                return route.continue_()
            if path == BASE + "/learning/comprehensions/reflections" and request.method == "POST":
                body = json.loads(request.post_data or "{}")
                submissions.append(body)
                return route.fulfill(
                    json={
                        "id": body.get("attempt_id", "att-1"),
                        "concept_id": "comprehensions",
                        "version_id": VERS["id"],
                        "kind": "practiced",
                        "created_at": "2026-01-01T00:00:00Z",
                        "details": {
                            "answer": body.get("answer", ""),
                            "evaluation": {
                                "status": "saved",
                                "data": None,
                                "cached": False,
                                "usage": {"requests": 0},
                            },
                            **(
                                {"hints_used": body["hints_used"]}
                                if "hints_used" in body
                                else {}
                            ),
                        },
                    }
                )
            if path == BASE + "/learning/comprehensions":
                return route.fulfill(
                    json=_lesson(
                        "comprehensions",
                        "Comprehensions",
                        "Filter collections concisely.",
                        COMP_EVIDENCE,
                        COMP_FACT,
                        [],
                    )
                )
            if path in fixtures:
                return route.fulfill(json=fixtures[path])
            return route.fulfill(status=404, json={"message": f"No fixture: {path}"})

        page.route("**/*", replay)
        return page, errors, submissions

    def _open_reflection(page):
        page.goto(url + "/?tab=Knowledge", wait_until="domcontentloaded")
        page.get_by_role("button", name="Concepts", exact=True).click()
        page.get_by_role("button", name="Comprehensions", exact=True).first.click()
        expect(page.get_by_role("heading", name="Comprehensions", exact=True)).to_be_visible()
        section = page.locator("section.fg-lesson-section").filter(
            has=page.get_by_role("heading", name="Reflect in your own words")
        )
        expect(section).to_be_visible()
        return section

    def _wait_for_submissions(page, submissions, expected):
        for _ in range(50):
            if len(submissions) >= expected:
                return
            page.wait_for_timeout(100)
        assert len(submissions) == expected, f"Expected {expected} submissions, got {submissions}"

    # A. Hint opened then hidden persists across depth switch and reload; no source sharing.
    page, errors, submissions = _setup_page(block_storage=False)
    section = _open_reflection(page)
    section.get_by_role("button", name="Show hint").click()
    expect(section.get_by_text("Look at the cited expression.")).to_be_visible()
    section.get_by_role("button", name="Hide hint").click()
    expect(section.get_by_role("button", name="Show hint")).to_be_visible()

    page.get_by_label("Lesson depth").select_option("technical")
    expect(section).to_be_visible()

    page.reload(wait_until="domcontentloaded")
    section = _open_reflection(page)
    section.get_by_label("Your explanation").fill("Filters only active items.")
    section.get_by_role("button", name="Save reflection").click()
    _wait_for_submissions(page, submissions, 1)
    assert submissions[0].get("hints_used") == 1, submissions[0]
    assert submissions[0].get("evaluate") is False, submissions[0]

    # B. Missing storage key stays unknown rather than claiming unassisted (0).
    page.evaluate("() => localStorage.removeItem('understood:reflection-hint:ex-comprehensions')")
    page.reload(wait_until="domcontentloaded")
    section = _open_reflection(page)
    page.evaluate("() => localStorage.removeItem('understood:reflection-hint:ex-comprehensions')")
    section.get_by_label("Your explanation").fill("Checks active key.")
    section.get_by_role("button", name="Save reflection").click()
    _wait_for_submissions(page, submissions, 2)
    assert "hints_used" not in submissions[1], submissions[1]
    assert submissions[1].get("evaluate") is False, submissions[1]
    assert not errors, errors
    page.close()

    # C. Blocked/unavailable storage stays unknown when unopened, records 1 when opened in-session.
    blocked_page, blocked_errors, blocked_submissions = _setup_page(block_storage=True)
    section = _open_reflection(blocked_page)
    section.get_by_label("Your explanation").fill("Keeps active rows.")
    section.get_by_role("button", name="Save reflection").click()
    _wait_for_submissions(blocked_page, blocked_submissions, 1)
    assert "hints_used" not in blocked_submissions[0], blocked_submissions[0]
    assert blocked_submissions[0].get("evaluate") is False, blocked_submissions[0]

    section.get_by_role("button", name="Show hint").click()
    section.get_by_role("button", name="Hide hint").click()
    section.get_by_label("Your explanation").fill("Still tracks opened hint.")
    section.get_by_role("button", name="Save reflection").click()
    _wait_for_submissions(blocked_page, blocked_submissions, 2)
    assert blocked_submissions[1].get("hints_used") == 1, blocked_submissions[1]
    assert blocked_submissions[1].get("evaluate") is False, blocked_submissions[1]
    assert not blocked_errors, blocked_errors
    blocked_page.close()


def verify_membership_and_ternary_facts(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 844})
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    active_fact = {"current": MEMBERSHIP_FACT}
    topics = [
        {
            "id": "functions",
            "name": "Functions",
            "description": "Return computed values.",
            "category": "Programming",
            "aliases": [],
            "prerequisites": [],
            "evidence": [
                {
                    "id": SUM_EVIDENCE["id"],
                    "path": SUM_FILE["path"],
                    "start_line": 2,
                    "end_line": 2,
                }
            ],
        },
    ]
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
        BASE + "/learning/functions/activity": {
            "states": {"functions": "explored"},
            "reviews": [],
            "attempts": [],
            "recent": [{"id": "functions", "name": "Functions"}],
        },
        BASE + "/concepts": {"concepts": topics},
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
        BASE + "/files/" + SUM_FILE["id"]: _file_payload(SUM_FILE, SUM_TEXT),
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
        if path == BASE + "/learning/functions":
            return route.fulfill(
                json=_lesson(
                    "functions",
                    "Functions",
                    "Return computed values.",
                    SUM_EVIDENCE,
                    active_fact["current"],
                    [],
                )
            )
        if path in fixtures:
            return route.fulfill(json=fixtures[path])
        return route.fulfill(status=404, json={"message": f"No fixture: {path}"})

    page.route("**/*", replay)

    # membership_return on fresh lesson load
    page.goto(url + "/?tab=Knowledge", wait_until="domcontentloaded")
    page.get_by_role("button", name="Concepts", exact=True).click()
    page.get_by_role("button", name="Functions", exact=True).first.click()
    expect(page.get_by_role("heading", name="Functions", exact=True)).to_be_visible()
    practice = page.locator("section.fg-fact-practice")
    expect(practice).to_be_visible()
    expect(practice).to_have_attribute("data-fact-kind", "membership_return")
    expect(practice.get_by_text("Operator:", exact=False)).to_be_visible()
    _assert_responsive_and_accessible(page)
    practice.get_by_role("radio", name="Present value").check()
    practice.get_by_role("radio", name="False", exact=True).check()
    expect(practice.locator(".fg-fact-feedback")).to_have_attribute("data-correct", "false")
    practice.get_by_role("radio", name="True", exact=True).check()
    expect(practice.locator(".fg-fact-feedback")).to_have_attribute("data-correct", "true")
    practice.get_by_role("radio", name="Absent value").check()
    practice.get_by_role("radio", name="False", exact=True).check()
    expect(practice.locator(".fg-fact-feedback")).to_have_attribute("data-correct", "true")

    # ternary_return on uncached depth ("detailed")
    active_fact["current"] = TERNARY_FACT
    page.get_by_label("Lesson depth").select_option("detailed")
    expect(practice).to_be_visible()
    expect(practice).to_have_attribute("data-fact-kind", "ternary_return")
    expect(practice.get_by_text("Condition:", exact=False)).to_be_visible()
    _assert_responsive_and_accessible(page)
    practice.get_by_role("radio", name="Truthy input").check()
    practice.get_by_role("radio", name='"off"', exact=True).check()
    expect(practice.locator(".fg-fact-feedback")).to_have_attribute("data-correct", "false")
    practice.get_by_role("radio", name='"on"', exact=True).check()
    expect(practice.locator(".fg-fact-feedback")).to_have_attribute("data-correct", "true")
    practice.get_by_role("radio", name="Falsy input").check()
    practice.get_by_role("radio", name='"off"', exact=True).check()
    expect(practice.locator(".fg-fact-feedback")).to_have_attribute("data-correct", "true")

    # len_return on uncached depth ("technical")
    active_fact["current"] = LEN_FACT
    page.get_by_label("Lesson depth").select_option("technical")
    expect(practice).to_be_visible()
    expect(practice).to_have_attribute("data-fact-kind", "len_return")
    _assert_responsive_and_accessible(page)
    practice.get_by_role("radio", name="Empty list").check()
    practice.get_by_role("radio", name="1", exact=True).check()
    expect(practice.locator(".fg-fact-feedback")).to_have_attribute("data-correct", "false")
    practice.get_by_role("radio", name="0", exact=True).check()
    expect(practice.locator(".fg-fact-feedback")).to_have_attribute("data-correct", "true")
    practice.get_by_role("radio", name="Three items").check()
    practice.get_by_role("radio", name="3", exact=True).check()
    expect(practice.locator(".fg-fact-feedback")).to_have_attribute("data-correct", "true")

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
            verify_membership_and_ternary_facts(browser, f"http://127.0.0.1:{args.port}", width)
            verify_reflection_hints(browser, f"http://127.0.0.1:{args.port}", width)
        browser.close()
    print("Execution fact and reflection hint Learn UI checks passed on phone and desktop.")
