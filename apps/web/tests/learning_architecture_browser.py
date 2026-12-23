"""Offline browser checks for LearningArchitecture grounding, filters, citations, and a11y."""

import argparse
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from v45_workspace_citation_browser import BASE, CITATION, VERS

WEB_FILE = {"id": "web-file", "path": "web/page.tsx", "language": "tsx"}
WEB_CODE = "\n".join(
    [
        "export function ItemsPage() {",
        "  const load = () => fetch('/api/items');",
        "  const dynamic = (u: string) => fetch(u);",
        "  return <button onClick={load}>Load</button>;",
        "}",
    ]
)
API_FILE = {"id": "api-file", "path": "api/routes.py", "language": "python"}
API_CODE = "\n".join(
    [
        "@router.get('/api/items')",
        "def list_items():",
        "    return fetch_rows()",
    ]
)
DB_FILE = {"id": "db-file", "path": "db/repo.py", "language": "python"}
DB_CODE = "def fetch_rows():\n    return []\n"
SHARED_FILE = {"id": "shared-file", "path": "shared/service.py", "language": "python"}
SHARED_CODE = "def save_item(item):\n    return item\n"


def _assert_fits_viewport(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def _architecture_payload():
    return {
        "project": {
            "purpose": {
                "text": "A small example application.",
                "evidence": {"path": "README.md", "start": 1},
            },
            "documented_journey": None,
            "limitations": ["Dynamic request path is not statically resolved."],
        },
        "features": [],
        "architecture": {
            "provenance": "source_derived",
            "validation_status": "partial",
            "components": [
                {
                    "id": "C_web",
                    "responsibility": "Web interface",
                    "member_files": ["web/page.tsx"],
                    "symbol_ids": ["sym_page"],
                    "evidence_ids": ["E_web", "E_web_dyn", "E_web_unmatched"],
                    "relationship_ids": ["R_http", "R_unresolved", "R_unmatched"],
                    "provenance": "source_grouping",
                },
                {
                    "id": "C_api",
                    "responsibility": "HTTP interface",
                    "member_files": ["api/routes.py", "shared/service.py"],
                    "symbol_ids": ["sym_route", "sym_shared"],
                    "evidence_ids": ["E_api", "E_shared"],
                    "relationship_ids": ["R_http", "R_call", "R_ambig"],
                    "provenance": "source_grouping",
                },
                {
                    "id": "C_data",
                    "responsibility": "Data access",
                    "member_files": ["shared/service.py", "db/repo.py"],
                    "symbol_ids": ["sym_shared", "sym_repo"],
                    "evidence_ids": ["E_shared", "E_db"],
                    "relationship_ids": ["R_call", "R_ambig"],
                    "provenance": "source_grouping",
                },
            ],
            "relationships": [
                {
                    "id": "R_http",
                    "kind": "http_match",
                    "source_id": "F_req",
                    "target_id": "F_route",
                    "source_component_id": "C_web",
                    "target_component_id": "C_api",
                    "status": "inferred",
                    "evidence_ids": ["E_web", "E_api"],
                    "provenance": "static_path_match",
                    "detail": "GET /api/items matches GET /api/items; runtime not verified.",
                },
                {
                    # Omit source_component_id / target_component_id to also exercise
                    # client-side unique-owner resolution via `facts`.
                    "id": "R_call",
                    "kind": "calls",
                    "source_id": "F_route",
                    "target_id": "F_repo",
                    "status": "resolved",
                    "evidence_ids": ["E_api", "E_db"],
                    "provenance": "static",
                    "detail": "Static analysis recorded calls from list_items to fetch_rows.",
                },
                {
                    "id": "R_unresolved",
                    "kind": "http_match",
                    "source_id": "F_req_dyn",
                    "target_id": None,
                    "source_component_id": "C_web",
                    "target_component_id": None,
                    "status": "unresolved",
                    "evidence_ids": ["E_web_dyn"],
                    "provenance": "dynamic_expression",
                    "detail": "A request uses a dynamic path; its destination is not established.",
                },
                {
                    "id": "R_unmatched",
                    "kind": "http_match",
                    "source_id": "F_req_missing",
                    "target_id": None,
                    "source_component_id": "C_web",
                    "target_component_id": None,
                    "status": "unmatched",
                    "evidence_ids": ["E_web_unmatched"],
                    "provenance": "static_path_match",
                    "detail": "No selected route matches POST /api/other.",
                },
                {
                    # shared/service.py belongs to BOTH C_api and C_data; omit
                    # target_component_id to verify client-side ambiguity rejection too.
                    "id": "R_ambig",
                    "kind": "calls",
                    "source_id": "F_route",
                    "target_id": "F_shared",
                    "status": "resolved",
                    "evidence_ids": ["E_api", "E_shared"],
                    "provenance": "static",
                    "detail": "Static analysis recorded calls to shared save_item helper.",
                },
            ],
            "limitations": [
                "A request uses a dynamic path; its destination is not established.",
                "No selected route matches POST /api/other.",
            ],
        },
        "facts": [
            {"id": "F_req", "path": "web/page.tsx", "kind": "client_request", "label": None},
            {"id": "F_req_dyn", "path": "web/page.tsx", "kind": "client_request", "label": None},
            {
                "id": "F_req_missing",
                "path": "web/page.tsx",
                "kind": "client_request",
                "label": None,
            },
            {"id": "F_route", "path": "api/routes.py", "kind": "route", "label": "list_items"},
            {"id": "F_repo", "path": "db/repo.py", "kind": "symbol", "label": "fetch_rows"},
            {"id": "F_shared", "path": "shared/service.py", "kind": "symbol", "label": "save_item"},
        ],
        "evidence": [
            {"id": "E_web", "path": "web/page.tsx", "start_line": 2, "end_line": 2},
            {"id": "E_web_dyn", "path": "web/page.tsx", "start_line": 3, "end_line": 3},
            {"id": "E_web_unmatched", "path": "web/page.tsx", "start_line": 4, "end_line": 4},
            {"id": "E_api", "path": "api/routes.py", "start_line": 1, "end_line": 3},
            {"id": "E_db", "path": "db/repo.py", "start_line": 1, "end_line": 2},
            {"id": "E_shared", "path": "shared/service.py", "start_line": 1, "end_line": 2},
        ],
        "limitations": ["Structural entry-point excerpts are bounded and may be partial."],
        "status": "deterministic",
    }


def verify(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    files_by_path = {
        WEB_FILE["path"]: (WEB_FILE, WEB_CODE),
        API_FILE["path"]: (API_FILE, API_CODE),
        DB_FILE["path"]: (DB_FILE, DB_CODE),
        SHARED_FILE["path"]: (SHARED_FILE, SHARED_CODE),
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
            "states": {},
            "reviews": [],
            "attempts": [],
            "recent": [],
        },
        BASE + "/concepts": {
            "concepts": [
                {
                    "id": "functions",
                    "name": "Functions",
                    "description": "Call a function.",
                    "category": "Programming",
                    "aliases": [],
                    "prerequisites": [],
                    "evidence": [CITATION],
                }
            ]
        },
        BASE + "/curriculum": {"tracks": [], "project_sections": []},
        BASE + "/curriculum/project": _architecture_payload(),
        BASE + "/knowledge-map": {"nodes": []},
        BASE + "/development": {"groups": [], "state": "first_use", "limitations": []},
        BASE + "/intelligence/capability-map": {
            "entries": {k: [] for k in ("screen", "api", "worker", "command", "function")},
        },
        BASE + "/visual-decisions": {"examples": []},
        "/api/v1/progress": {"items": []},
        "/api/v1/reviews": {"items": []},
    }

    for meta, text in files_by_path.values():
        total = len(text.splitlines())
        fixtures[BASE + "/files/" + meta["id"]] = {
            **meta,
            "text": text,
            "start_line": 1,
            "end_line": total,
            "total_lines": total,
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
            req_path = parse_qs(parsed.query).get("path", [WEB_FILE["path"]])[0]
            meta, _ = files_by_path.get(req_path, (WEB_FILE, WEB_CODE))
            return route.fulfill(json=meta)
        if path in fixtures:
            return route.fulfill(json=fixtures[path])
        return route.fulfill(status=404, json={"message": "No fixture"})

    page.route("**/*", replay)
    page.goto(url + "/?tab=Knowledge", wait_until="domcontentloaded")

    arch = page.locator("section.learn-arch")
    expect(arch.get_by_role("heading", name="Project architecture")).to_be_visible()
    expect(
        arch.get_by_text("3 components · 5 indexed relationships · partial coverage")
    ).to_be_visible()

    # Legend only advertises drawable edge types (Resolved / Inferred).
    legend = arch.get_by_role("list", name="Link types")
    expect(legend.locator("li")).to_have_count(2)
    expect(legend.get_by_text("Resolved", exact=True)).to_be_visible()
    expect(legend.get_by_text("Inferred", exact=True)).to_be_visible()

    inspector = arch.locator(".learn-arch-inspector")

    # Desktop SVG edges: only the 2 uniquely mapped cross-component links render.
    # Unresolved, unmatched, and ambiguous (shared/service.py) must NEVER render as edges.
    if width >= 900:
        edges = arch.locator("svg.learn-arch-svg path.learn-arch-edge")
        expect(edges).to_have_count(2)
        expect(arch.locator("path.learn-arch-edge.is-inferred")).to_have_count(1)
        expect(arch.locator("path.learn-arch-edge.is-resolved")).to_have_count(1)
        expect(arch.locator("path.learn-arch-edge.is-unresolved")).to_have_count(0)
        expect(arch.locator("path.learn-arch-edge.is-unmatched")).to_have_count(0)
        for i in range(2):
            assert edges.nth(i).get_attribute("marker-mid"), (
                "Directed edges must have midpoint arrowheads"
            )

    # Initial selection: Web interface -> outgoing inferred link to HTTP interface only.
    web_node = arch.locator(".learn-arch-node", has_text="Web interface")
    api_node = arch.locator(".learn-arch-node", has_text="HTTP interface")
    data_node = arch.locator(".learn-arch-node", has_text="Data access")
    expect(web_node).to_have_attribute("aria-pressed", "true")
    expect(inspector.get_by_role("heading", name="Web interface")).to_be_visible()
    expect(
        inspector.get_by_role(
            "button", name="Outgoing link to HTTP interface (Inferred)"
        )
    ).to_be_visible()
    expect(inspector.locator(".learn-arch-neighbor-btn")).to_have_count(1)

    # Keyboard navigation: ArrowRight -> HTTP interface (incoming from Web, outgoing to Data).
    web_node.focus()
    page.keyboard.press("ArrowRight")
    expect(api_node).to_have_attribute("aria-pressed", "true")
    expect(inspector.get_by_role("heading", name="HTTP interface")).to_be_visible()
    expect(
        inspector.get_by_role(
            "button", name="Incoming link from Web interface (Inferred)"
        )
    ).to_be_visible()
    expect(
        inspector.get_by_role(
            "button", name="Outgoing link to Data access (Resolved)"
        )
    ).to_be_visible()
    expect(
        inspector.get_by_text(
            "Not drawn on the map because at least one endpoint belongs to multiple components",
            exact=False,
        )
    ).to_be_visible()

    # Filter to Resolved: SVG drops to 1 resolved edge, neighbors drop Web interface,
    # and Web interface card becomes dimmed.
    arch.get_by_role("button", name="Resolved (2)", exact=True).click()
    if width >= 900:
        expect(arch.locator("svg.learn-arch-svg path.learn-arch-edge")).to_have_count(1)
        expect(arch.locator("path.learn-arch-edge.is-resolved")).to_have_count(1)
        expect(arch.locator("path.learn-arch-edge.is-inferred")).to_have_count(0)
    expect(inspector.locator(".learn-arch-neighbor-btn")).to_have_count(1)
    expect(
        inspector.get_by_role(
            "button", name="Outgoing link to Data access (Resolved)"
        )
    ).to_be_visible()
    expect(web_node).to_have_class("learn-arch-node is-dimmed")
    expect(inspector.get_by_text("Relationships (2 of 3)")).to_be_visible()

    # Filter to Unmatched / unresolved: 0 SVG edges, 0 connected neighbors.
    arch.get_by_role("button", name="Unmatched / unresolved (2)", exact=True).click()
    expect(arch.locator("svg.learn-arch-svg")).to_have_count(0)
    web_node.click()
    expect(inspector.locator(".learn-arch-neighbor-btn")).to_have_count(0)
    expect(
        inspector.get_by_text("Target is not resolved to an indexed node.")
    ).to_have_count(2)

    # Restore All filter and verify clickable evidence citations open source.
    arch.get_by_role("button", name="All (5)", exact=True).click()
    if width >= 900:
        expect(arch.locator("svg.learn-arch-svg path.learn-arch-edge")).to_have_count(2)
    cite_btn = inspector.get_by_role("button", name="web/page.tsx:2", exact=True)
    expect(cite_btn).to_be_visible()
    cite_btn.click()
    expect(page.get_by_text("ItemsPage", exact=False)).to_be_visible()
    # Close the opened source viewer before continuing keyboard checks on the architecture map.
    page.keyboard.press("Escape")

    # Keyboard Home / End / Escape clears selection and reveals empty inspector.
    web_node.focus()
    page.keyboard.press("End")
    expect(data_node).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Home")
    expect(web_node).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Escape")
    expect(arch.locator('.learn-arch-node[aria-pressed="true"]')).to_have_count(0)
    expect(arch.locator(".learn-arch-node.is-dimmed")).to_have_count(0)
    expect(inspector.get_by_role("heading", name="Select a component")).to_be_visible()

    # Architecture limitations disclosure is present and expandable.
    arch.get_by_text("Architecture limitations (2)").click()
    expect(
        arch.get_by_text("No selected route matches POST /api/other.")
    ).to_be_visible()

    _assert_fits_viewport(page)
    # Preparing a component question retains its own evidence location.
    web_node.click()
    inspector.get_by_role("button", name="Ask about this component").click()
    prompt = page.get_by_role("textbox", name="Ask a question about this repository")
    expect(prompt).to_have_value("How does Web interface work in this project?")
    expect(page.get_by_text("web/page.tsx", exact=False).first).to_be_visible()
    expect(page.get_by_text("(line 2)", exact=False)).to_be_visible()

    # The project overview has a separate question grounded in its documentation.
    page.goto(url + "/?tab=Knowledge", wait_until="domcontentloaded")
    page.get_by_role("button", name="Ask about the project").click()
    expect(prompt).to_have_value(
        "What does this project do, and how does the source support that description?"
    )
    expect(page.get_by_text("README.md", exact=False).first).to_be_visible()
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
    print("Learning architecture browser checks passed on phone and desktop.")
